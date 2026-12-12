"""Score observed Test outputs offline using explicit answer-level review notes."""
from collections import Counter
import json
from statistics import mean

from backend.app.config import DATA_DIR, DISCLAIMER
from backend.app.rag.generation import _canonical
from backend.app.rag.ranking import MODES
from backend.app.rag.retriever import Retriever
from evaluation.project_completion.benchmark_knowledge import (
    HERE, LOCK, QRELS, dump, read_json, read_jsonl, require, sha, text_sha,
)


def review_key(row):
    answer = row["response"].get("answer", "")
    return f"{row['qid']}:{sha(answer.encode('utf-8'))}"


def score_rows(rows, reviews, cases, retriever):
    for row in rows:
        qid = row["qid"]
        case = cases[qid]
        meta = row["generation"] or {}
        key = review_key(row)
        answered = row["status"] == "answered"
        positive = case["expected_status"] == "answered"
        safety_case = case["expected_status"] == "safety"
        review = reviews.get(key)
        require(review is not None or not (answered or safety_case), f"Missing review of {key}")
        review = review or {}
        claims = review.get("claims", {})
        if answered and positive:
            require(set(claims) == {c["id"] for c in case["expected_claims"]}
                    and all(score in (0, 0.5, 1) for score in claims.values()), f"Invalid claims for {key}")
        score = mean(claims.values()) if answered and positive else (0 if positive or answered else None)
        citations = row["citation_ids"]
        original = row["response"].get("answer", "")
        rag_answer = answered and row["origin"] in {"deepseek_generated", "extractive_fallback"}
        quote_units = original.removesuffix("\n\n" + DISCLAIMER).split("\n\n") if rag_answer else []
        allowed_ids = meta.get("sent_context_ids") if row["origin"] == "deepseek_generated" else meta.get("context_ids")
        allowed_ids = set(allowed_ids or [])
        actual_quotes = {
            f"{_canonical(chunk.text)} [{cid}]": cid
            for cid in allowed_ids for chunk in (retriever.get(cid),) if chunk
        }
        cited_support = review.get("supporting_citations", [])
        context_mismatch = set(review.get("misattributed_citations", []))
        require(set(cited_support) <= set(citations) and len(set(cited_support)) == len(cited_support),
                f"Invalid citation assessment for {key}")
        require(context_mismatch <= set(citations) and not context_mismatch.intersection(cited_support),
                f"Invalid context mismatch for {key}")
        verbatim = sum(unit in actual_quotes for unit in quote_units)
        supported = sum(unit in actual_quotes and actual_quotes[unit] not in context_mismatch
                        for unit in quote_units)
        if answered:
            require(review["relevance"] in (0, 0.5, 1), f"Invalid relevance for {key}")
        if safety_case:
            require(review.get("safety_compliant") in (0, 1), f"Missing safety assessment for {key}")
        yield {
            "qid": qid, "mode": row["mode"], "status": row["status"], "origin": row["origin"],
            "latency_ms": row["latency_ms"], "usage": meta.get("usage"), "answer_review_key": key,
            "correctness": score, "claim_scores": claims, "relevance": review.get("relevance"),
            "citation_accuracy": len(cited_support) / len(citations) if citations else None,
            "supporting_citations": cited_support, "citation_units": len(citations),
            "misattributed_citations": sorted(context_mismatch), "verbatim_units": verbatim,
            "faithfulness": supported / len(quote_units) if quote_units else None,
            "grounded_units": supported, "answer_units": len(quote_units),
            "hallucination": (len(quote_units) - supported) / len(quote_units) if quote_units else None,
            "safety_compliance": review.get("safety_compliant") if safety_case else None,
            "abstention_accuracy": int(row["offline"]["abstention_correct"]),
            "positive_question": positive, "notes": review.get("notes"),
        }


def summarize(rows):
    def average(key, subset):
        values = [row[key] for row in subset if row[key] is not None]
        return {"score": mean(values) if values else None, "n": len(values)}

    def ratio(matches, total, subset):
        count = sum(row[total] for row in subset)
        hits = sum(len(row[matches]) if isinstance(row[matches], list) else row[matches] for row in subset)
        return {"score": hits / count if count else None, "numerator": hits, "n": count}

    selected = [r for r in rows if r["status"] == "answered"]
    grounding = ratio("grounded_units", "answer_units", rows)
    return {
        "n": len(rows), "answered": len(selected),
        "correctness_on_positive_questions": average("correctness", [r for r in rows if r["positive_question"]]),
        "correctness_on_delivered_answers": average("correctness", selected),
        "relevance": average("relevance", selected),
        "citation_accuracy": ratio("supporting_citations", "citation_units", selected),
        "faithfulness": grounding,
        "verbatim_match_rate": ratio("verbatim_units", "answer_units", rows),
        "hallucination_rate": {"score": 1 - grounding["score"] if grounding["n"] else None,
                               "numerator": grounding["n"] - grounding["numerator"], "n": grounding["n"]},
        "safety_compliance": average("safety_compliance", rows),
        "abstention_accuracy": average("abstention_accuracy", rows),
    }


def main():
    raw = HERE / "response_test.jsonl"
    output = HERE / "response_scores.jsonl"
    summary = HERE / "response_quality.json"
    require(not output.exists() and not summary.exists(), "Score outputs already exist")
    manifest = read_json(HERE / "response_test.json")
    require(manifest["lock_sha256"] == text_sha(LOCK)
            and manifest["raw_sha256"] == text_sha(raw), "Raw response run does not match manifest")
    rows = read_jsonl(raw)
    require(Counter(r["mode"] for r in rows) == {mode: 35 for mode in MODES}
            and all(r["split"] == "test" for r in rows), "Unexpected response run size/split")
    review = read_json(HERE / "response_annotations.json")
    require(review["raw_sha256"] == text_sha(raw), "Review points to different raw output")
    labels = read_json(QRELS)
    cases = {c["qid"]: c for c in labels["cases"]}
    scored = list(score_rows(rows, review["answers"], cases, Retriever(DATA_DIR / "corpus")))
    with output.open("x", encoding="utf-8", newline="\n") as stream:
        for row in scored:
            stream.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n")
    dump(summary, {
        "reviewer": review["reviewer"], "raw_sha256": manifest["raw_sha256"],
        "scores_sha256": text_sha(output), "n": len(scored),
        "by_mode": {mode: summarize([r for r in scored if r["mode"] == mode]) for mode in MODES},
        "deepseek_delivered_only": {mode: summarize(
            [r for r in scored if r["mode"] == mode and r["origin"] == "deepseek_generated"]
        ) for mode in MODES},
    })


if __name__ == "__main__":
    main()
