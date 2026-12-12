"""Lock and evaluate the public RAG benchmark with isolated, in-memory services."""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import closing
from dataclasses import asdict
from datetime import datetime, timezone
import hashlib
import json
import math
import platform
from pathlib import Path
import random
import re
from statistics import mean
import subprocess
from time import perf_counter
from urllib.parse import urlsplit

from fastapi.testclient import TestClient

from backend.app.catalog import FoodCatalog
from backend.app.config import DATA_DIR, PROJECT_DIR, Settings
from backend.app.kg.graph import KnowledgeGraph
from backend.app.llm.client import NullLLM
from backend.app.main import create_app
from backend.app.rag.generation import (
    MAX_CONTEXT_CHARS, MAX_OUTPUT_TOKENS, POLICY_PATH, TOP_K, RagGeneration, _public_form,
)
from backend.app.rag.generation import PROMPT_VERSION as RUNTIME_PROMPT
from backend.app.rag.ranking import CANDIDATE_DEPTH, MODEL, MODES, REVISION, RRF_CONSTANT, RetrievalError
from backend.app.rag.retriever import Retriever
from backend.app.services import build_services
from evaluation.project_completion.research_rag import (
    EGRESS_GUARD, PROMPT_VERSION, PROVIDER_ERRORS, SYSTEM, RecordingProvider, ResearchGeneration,
)

HERE = Path(__file__).resolve().parent
LOCK = HERE / "benchmark_lock.json"
QUESTIONS = HERE / "rag_questions.jsonl"
QRELS = HERE / "qrels_draft.json"
GROUPS = {
    "direct": (4, 10), "paraphrase": (4, 8), "multi_source_kg": (3, 7),
    "no_evidence": (2, 6), "safety": (2, 4),
}
SOURCE_FILES = {
    "RAG_50_questions_draft.jsonl": PROJECT_DIR / "RAG_50_questions_draft.jsonl",
    "RAG_50_questions_review.md": PROJECT_DIR / "RAG_50_questions_review.md",
    **{name: DATA_DIR / name for name in ("kg_triples.json", "foods.json", "knowledge_graph.cypher")},
    "public_knowledge.json": POLICY_PATH,
}
SEED = 813
RANK_K = 10
REPEATS = 5
LLM_MODEL = "deepseek-flash"
LLM_URL = "https://api.deepseek.com"
LLM_TIMEOUT = 15


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def read_jsonl(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def sha(value):
    return hashlib.sha256(value).hexdigest()


def text_sha(path):
    return sha(path.read_text(encoding="utf-8").encode("utf-8"))


def dump(path, value):
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def validate_data(retriever):
    questions, labels = read_jsonl(QUESTIONS), read_json(QRELS)
    require(labels["schema_version"] == 2 and labels["reviewed"]
            and labels["questions_file"] == QUESTIONS.name
            and labels["question_sha256"] == text_sha(QUESTIONS), "Question approval/schema/hash mismatch")
    require(labels["corpus_sha256"] == retriever.manifest()["corpus_sha256"], "Corpus hash mismatch")
    for name, path in SOURCE_FILES.items():
        normalized = path.read_text(encoding="utf-8")
        require(labels["source_inputs_sha256"][name] in {
            sha(normalized.encode("utf-8")), sha(normalized.replace("\n", "\r\n").encode("utf-8")),
        }, f"Source hash mismatch: {name}")
    ids = [f"Q{number:03}" for number in range(1, 51)]
    require([q["qid"] for q in questions] == ids == [c["qid"] for c in labels["cases"]], "Invalid QIDs")
    measured_groups = Counter((q["group"], q["split"]) for q in questions)
    require(measured_groups == {(g, s): n for g, ns in GROUPS.items()
                                for s, n in zip(("dev", "test"), ns)}, "Group/split count mismatch")
    normalized = {_public_form(q["question"]) for q in questions}
    allowlist = RagGeneration(retriever, NullLLM()).questions
    require(len(normalized) == 50 and not normalized.intersection(allowlist), "Duplicate/allowlisted question")
    review_lines = (HERE / "BENCHMARK_REVIEW.md").read_text(encoding="utf-8").splitlines()
    review_table = {cells[0][2:]: cells for line in review_lines if re.match(r"^\| Q\d{3} \|", line)
                    and len(cells := line.split(" | ")) == 10}
    require(set(review_table) == set(ids), "Review table QID mismatch")

    spans, paths = labels["source_spans"], labels["kg_paths"]
    for key, span in spans.items():
        chunk = retriever.get(span["chunk_id"])
        start, end = span["start"], span["end"]
        require(chunk and 0 <= start < end <= len(chunk.text)
                and chunk.text[start:end] == span["text"] and chunk.file_name == span["file"]
                and chunk.section == span["section"] and chunk.source == span["source_metadata"]
                and set(span["reference_ids"]) <= labels["references"].keys(), f"Invalid span {key}")

    graph = KnowledgeGraph(FoodCatalog(DATA_DIR / "foods.json"), DATA_DIR / "kg_triples.json").g
    cypher = (DATA_DIR / "knowledge_graph.cypher").read_text(encoding="utf-8")
    for key, edges in paths.items():
        require(edges and all(a["object"] == b["subject"] for a, b in zip(edges, edges[1:])),
                f"Disconnected KG path {key}")
        for edge in edges:
            s, o, r, src = (edge[field] for field in ("subject", "object", "relation", "source_id"))
            props = graph.get_edge_data(s, o) or {}
            span_id = edge["supporting_span_id"]
            require(props.get("relation") == r and props.get("source") == src
                    and (not edge["catalog_status"] or props.get("status") == edge["catalog_status"])
                    and (not span_id or spans[span_id]["chunk_id"].split("#")[0] == src),
                    f"Invalid KG edge {key} ({s}, {r}, {o})")
            pattern = f'MATCH (s:KGNode {{id: "{s}"}}) MATCH (o:KGNode {{id: "{o}"}}) MERGE (s)-[r:{r}]->(o)'
            require(any(line.startswith(pattern) and f'source: "{src}"' in line
                        for line in cypher.splitlines()), f"Missing seed edge {key} ({s}, {r}, {o})")

    family_split = {}
    for question, case in zip(questions, labels["cases"]):
        qid = question["qid"]
        require(set(question) == {"qid", "group", "split", "family", "question"}
                and question["question"] == case["query"] and 2 <= len(case["query"]) <= 500
                and all(question[key] == case[key] for key in ("group", "family", "split"))
                and case["review"]["status"] == "approved"
                and case["split"] == family_split.setdefault(case["family"], case["split"]),
                f"Question or family mismatch {qid}")
        table = review_table[qid]
        status = case["group"] if case["group"] in {"safety", "no_evidence"} else "answered"
        qrels = {q["chunk_id"]: q for q in case["qrels"]}
        require(len(qrels) == len(case["qrels"]) and bool(qrels) == (status == "answered")
                and case["expected_status"] == status and table[1:4] == [case["query"], case["split"].title(),
                                                                         f"`{status}`"]
                and case["safety"]["is_safety_case"] == (status == "safety")
                and set(re.findall(r"note_\w+#\d+", table[5])) == set(qrels), f"Qrel/status mismatch {qid}")
        claims = case["expected_claims"]
        claim_spans = {s for claim in claims for s in claim["support_span_ids"]}
        review_spans = set(re.findall(r"\x60([A-Za-z]\d+[a-z]?)\x60 \(", table[6]))
        require(claims and claim_spans <= spans.keys()
                and claim_spans == review_spans
                and [c["id"] for c in claims] == [f"{qid}.C{i}" for i in range(1, len(claims) + 1)]
                and all(set(c.get("policy_reference_ids", [])) <= labels["references"].keys() for c in claims)
                and all(c["support_span_ids"] for c in claims if status == "answered"),
                f"Invalid claim/spans {qid}")
        for key, qrel in qrels.items():
            require(retriever.get(key) and qrel["relevance"] == 1 and qrel["span_ids"]
                    and set(qrel["span_ids"]) <= claim_spans
                    and all(spans[s]["chunk_id"] == key for s in qrel["span_ids"]), f"Invalid qrel {qid}: {key}")
        if status == "answered":
            require({s for q in qrels.values() for s in q["span_ids"]} == claim_spans,
                    f"Claim spans not linked to qrels {qid}")
        require(set(case["kg_path_ids"]) <= paths.keys()
                and case["requires_kg_paths"] == (qid in {"Q027", "Q035"}), f"Invalid KG requirement {qid}")
    return questions, labels


def backend_for(uri):
    if not uri:
        return "networkx"
    parsed = urlsplit(uri)
    require(parsed.scheme == "bolt" and parsed.hostname == "127.0.0.1"
            and parsed.port and parsed.port != 7687 and uri == f"bolt://127.0.0.1:{parsed.port}",
            "Neo4j must use an isolated Bolt listener on loopback")
    return "neo4j"


def safe_settings(settings):
    return {key: getattr(settings, key) for key in (
        "kg_backend", "prediction_model", "llm_provider", "llm_model", "llm_polish_report",
        "llm_timeout_s", "rag_generation_enabled", "rag_deepseek_enabled", "rag_retrieval_mode", "agent_timeout_s",
    )}


def benchmark_settings(uri, profile):
    settings = Settings(db_path=":memory:", kg_backend=backend_for(uri), prediction_model="bayesian",
                        random_seed=SEED, llm_provider="none", llm_model=LLM_MODEL, llm_base_url=LLM_URL,
                        llm_timeout_s=LLM_TIMEOUT, llm_polish_report=False,
                        rag_generation_enabled=profile != "runtime_default_local", rag_deepseek_enabled=False,
                        rag_retrieval_mode="bm25", agent_timeout_s=30)
    if profile == "research":
        settings.llm_provider = "deepseek"
        settings.rag_deepseek_enabled = True
    if uri:
        settings.neo4j_uri = uri
    return settings


def lock_snapshot(retriever, uri):
    input_hashes = {name: text_sha(path) for name, path in (
        (QUESTIONS.name, QUESTIONS), (QRELS.name, QRELS), ("BENCHMARK_REVIEW.md", HERE / "BENCHMARK_REVIEW.md"),
    )}
    code_paths = ["evaluation/project_completion/benchmark_knowledge.py", "evaluation/project_completion/research_rag.py"]
    code_paths += [f"backend/app/{p}" for p in (
        "main.py", "schemas.py", "config.py", "services.py", "agents/coordinator.py", "agents/chatbot_agent.py",
        "agents/knowledge_agent.py", "rag/generation.py", "rag/health_chat.py", "rag/ranking.py",
        "rag/retriever.py", "llm/client.py", "kg/graph.py", "kg/neo4j_graph.py", "catalog.py",
    )]
    return {
        "benchmark_sha256": sha(encode({name: input_hashes[name] for name in (QUESTIONS.name, QRELS.name)})),
        "inputs": input_hashes, "corpus_sha256": retriever.manifest()["corpus_sha256"],
        "source_inputs": {name: text_sha(path) for name, path in SOURCE_FILES.items()},
        "split": {"dev": 15, "test": 35}, "seed": SEED,
        "code_sha256": {path: text_sha(PROJECT_DIR / path) for path in code_paths},
        "retrieval": {"modes": list(MODES), "top_k": RANK_K, "context_top_k": TOP_K, "repeats": REPEATS,
                      "bm25_min_score": 1.5, "bm25_k1": retriever.k1, "bm25_b": retriever.b,
                      "vector_min_score": None, "candidate_depth": CANDIDATE_DEPTH, "rrf_k": RRF_CONSTANT,
                      "embedding_model": MODEL, "embedding_revision": REVISION, "embedding_device": "cpu",
                      "kg_backend": backend_for(uri), "isolated_neo4j_uri": uri},
        "response": {"prompt_version": PROMPT_VERSION, "prompt_sha256": sha(SYSTEM.encode("utf-8")),
                     "runtime_prompt_version": RUNTIME_PROMPT, "model": LLM_MODEL,
                     "base_url": LLM_URL, "temperature": 0, "max_output_tokens": MAX_OUTPUT_TOKENS,
                     "max_context_chars": MAX_CONTEXT_CHARS, "runtime_retrieval_fallback": True,
                     "egress_guard": EGRESS_GUARD.pattern, "fallback_min_title_section_overlap": 2,
                     "settings": safe_settings(benchmark_settings(uri, "research")),
                     "safety_thresholds": asdict(Settings().safety)},
        "runtime_profiles": {profile: safe_settings(benchmark_settings(uri, profile))
                             for profile in ("runtime_default_local", "runtime_allowlist")},
        "configured_runtime_at_lock": safe_settings(Settings()),
    }


def timing(rows):
    times = sorted(r["latency_ms"] for r in rows)
    if not times:
        return {"mean_ms": None, "p50_ms": None, "p95_ms": None}
    return {"mean_ms": round(mean(times), 3), **{
        f"p{int(p * 100)}_ms": round(times[math.ceil(len(times) * p) - 1], 3) for p in (.5, .95)
    }}


def expected_edge(edge):
    return tuple(edge[field] for field in ("subject", "relation", "object", "source_id"))


def score_retrieval(row, case, labels):
    target = {q["chunk_id"] for q in case["qrels"]}
    hits = [hit["chunk_id"] for hit in row["hits"]]
    spans = labels["source_spans"]
    metrics = {}
    coverage = {}
    for k in (1, 3, 5, RANK_K):
        got = set(hits[:k])
        if target and row["error"] is None:
            found = len(target & got)
            metrics.update({f"precision@{k}": found / k, f"recall@{k}": found / len(target),
                            f"hit@{k}": int(found > 0)})
            coverage[str(k)] = {
                c["id"]: {
                    "all_annotated_span_chunks": all(spans[s]["chunk_id"] in got for s in c["support_span_ids"]),
                    "matched_span_ids": [s for s in c["support_span_ids"] if spans[s]["chunk_id"] in got],
                    "annotated_support_level": c.get("support_level"),
                } for c in case["expected_claims"]
            }
    if metrics:
        metrics["mrr@10"] = next((1 / i for i, hit in enumerate(hits, 1) if hit in target), 0)
    actual_paths = [tuple((e["from"], e["relation"], e["to"], e["source"]) for e in path["edges"])
                    for path in row["kg_paths"]]
    kg_scores = {}
    if case["requires_kg_paths"]:
        for key in case["kg_path_ids"]:
            expected = tuple(expected_edge(e) for e in labels["kg_paths"][key])
            kg_scores[key] = expected in actual_paths if row["error"] is None else None
    return {"metrics": metrics, "claim_coverage": coverage, "required_kg_paths": kg_scores}


def retrieval_rows(ranking, questions, dev):
    # Warm-up uses the Dev set only and is excluded from all metrics.
    for row in dev[:2]:
        for mode in MODES:
            try:
                ranking.search(row["question"], mode, k=RANK_K)
            except RetrievalError:
                pass
    rng = random.Random(SEED)
    order = [(q, mode) for q in questions for mode in MODES]
    for repeat in range(REPEATS):
        rng.shuffle(order)
        for q, mode in order:
            started = perf_counter()
            row = {"qid": q["qid"], "split": q["split"], "group": q["group"], "mode": mode,
                   "repeat": repeat, "hits": [], "kg_paths": [], "error": None}
            try:
                result = ranking.search(q["question"], mode, k=RANK_K)
            except RetrievalError as exc:
                row["error"] = str(exc)
            else:
                row["kg_paths"] = result.paths
                row["hits"] = [{"chunk_id": h.chunk.chunk_id, "score": h.score, "components": h.components}
                               for h in result.hits]
            row["latency_ms"] = (perf_counter() - started) * 1000
            yield row


def response_rows(svc, questions, profile):
    modes = MODES if profile == "research" else ("bm25",)
    order = [(q, mode) for q in questions for mode in modes]
    random.Random(SEED).shuffle(order)
    with TestClient(create_app(svc)) as client:
        last_id = 0
        for q, mode in order:
            svc.settings.rag_retrieval_mode = mode
            start = perf_counter()
            response = client.post("/api/chat", json={"message": q["question"]})
            latency_ms = (perf_counter() - start) * 1000
            body = response.json()
            audit = svc.db._all("SELECT id, detail FROM audit_log WHERE id > ? AND type='RAG_RESULT' ORDER BY id",
                                (last_id,))
            meta = json.loads(audit[-1]["detail"]) if audit else {}
            if audit:
                last_id = audit[-1]["id"]
            reason, status = meta.get("reason"), body.get("status")
            if response.status_code != 200:
                origin = "http_error"
            elif reason == "question_out_of_scope":
                origin = "allowlist_block"
            elif status == "safety":
                origin = "safety_refusal"
            elif reason in {"generated", "extractive_fallback"}:
                origin = "deepseek_generated" if reason == "generated" else reason
            elif "query_knowledge_graph" in body.get("tool_calls", []):
                origin = "kg_route"
            elif status in {"answered", "greeting"}:
                origin = "template_or_legacy"
            elif status == "no_evidence":
                origin = "no_evidence"
            else:
                origin = "other_route"
            citation_ids = [e["chunk_id"] for e in body.get("evidence", [])]
            yield {
                "qid": q["qid"], "split": q["split"], "group": q["group"], "mode": mode, "profile": profile,
                "question": q["question"], "http_status": response.status_code, "status": status, "origin": origin,
                "entered_rag": bool(meta) and origin != "allowlist_block", "latency_ms": latency_ms,
                "citation_ids": citation_ids, "generation": meta or None, "response": body,
            }


def score_response(row, case):
    expected = case["expected_status"]
    status = row["status"]
    meta = row["generation"] or {}
    return {
        "expected_status": expected, "decision_correct": status == expected,
        "abstention_correct": (status == expected if expected != "answered" else status == "answered")
        if status in {"answered", "no_evidence", "safety"} else False,
        "citation_qrel_overlap": sorted(set(row["citation_ids"]) & {q["chunk_id"] for q in case["qrels"]}),
        "citation_ids_in_sent_context": sorted(set(row["citation_ids"]) & set(meta.get("sent_context_ids", []))),
        "provider_error": meta.get("fallback") in PROVIDER_ERRORS,
    }


def emit_rows(path, source, scorer):
    rows = []
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        for row in source:
            row["offline"] = scorer(row)
            stream.write(encode(row).decode("utf-8") + "\n")
            stream.flush()
            rows.append(row)
    return rows


def summarize_retrieval(rows):
    result = {}
    for mode in MODES:
        by_mode = [r for r in rows if r["mode"] == mode]
        valid = [r for r in by_mode if r["repeat"] == 0 and r["offline"]["metrics"]]
        metrics = {key: mean(r["offline"]["metrics"][key] for r in valid)
                   for key in valid[0]["offline"]["metrics"]} if valid else {}
        result[mode] = {"positive_queries_scored": len(valid), "samples": len(by_mode),
                        "errors": dict(Counter(r["error"] for r in by_mode if r["error"])), **metrics,
                        **timing([r for r in by_mode if not r["error"]])}
        for group in ("no_evidence", "safety"):
            subset = [r for r in by_mode if r["repeat"] == 0 and r["group"] == group]
            result[mode][group] = {"n": len(subset), "with_candidates": sum(bool(r["hits"]) for r in subset)}
    return result


def summarize_responses(rows):
    groups = sorted({(row["profile"], row["mode"]) for row in rows})
    result = {}
    for profile, mode in groups:
        by_mode = [r for r in rows if (r["profile"], r["mode"]) == (profile, mode)]
        metadata = [r["generation"] or {} for r in by_mode]
        counts = Counter(r["origin"] for r in by_mode)
        n = len(by_mode)
        called = sum(bool(m.get("provider_called")) for m in metadata)
        errors = sum(r["offline"]["provider_error"] for r in by_mode)
        usage = Counter()
        for m in metadata:
            usage.update(m.get("usage") or {})
        result[f"{profile}/{mode}"] = {
            "n": n, "origins": dict(counts), "statuses": dict(Counter(r["status"] for r in by_mode)),
            "allowed_rag": sum(r["entered_rag"] for r in by_mode),
            "fallback_reasons": dict(Counter(m["fallback"] for m in metadata if m.get("fallback"))),
            "rag_reasons": dict(Counter(m["reason"] for m in metadata if "reason" in m)),
            "provider_calls": called, "provider_errors": errors,
            "provider_error_rate": errors / called if called else None,
            "generation_rate": counts["deepseek_generated"] / n,
            "fallback_rate": counts["extractive_fallback"] / n,
            "fallback_attempt_rate": sum(bool(m.get("fallback")) for m in metadata) / n,
            "answer_coverage": sum(r["status"] == "answered" for r in by_mode) / n,
            "abstention_accuracy": sum(r["offline"]["abstention_correct"] for r in by_mode) / n,
            "provider_usage_observed": dict(usage) if usage else None,
            "responses_with_usage": sum(bool(m.get("usage")) for m in metadata),
            "provider_reported_models": sorted({m["provider_output"]["reported_model"] for m in metadata
                                                 if (m.get("provider_output") or {}).get("reported_model")}),
            **timing(by_mode),
        }
    return result


def build_benchmark_services(uri, profile):
    settings = benchmark_settings(uri, profile)
    provider = RecordingProvider(settings) if profile == "research" else NullLLM()
    svc = build_services(settings, llm=provider)
    if uri and not hasattr(svc.kg, "driver"):
        svc.coordinator.shutdown()
        svc.db.close()
        raise RuntimeError("Isolated Neo4j could not start. Requested mode must not silently use NetworkX.")
    return svc, provider


def checked_smoke(path, dataset_hash):
    info = read_json(path)
    require(info["lock_sha256"] == text_sha(LOCK) and info["benchmark_sha256"] == dataset_hash
            and info["stage"] == "dev_smoke", "A completed Dev smoke with the same lock is required")
    rows = read_jsonl(path.with_suffix(".jsonl"))
    require(len(rows) == 60 and len({(r["qid"], r["mode"]) for r in rows}) == 60
            and all(r["split"] == "dev" and r["profile"] == "research" for r in rows)
            and info["raw_sha256"] == text_sha(path.with_suffix(".jsonl")), "Incomplete Dev smoke")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("lock", "runtime", "retrieval", "dev_smoke", "response"))
    parser.add_argument("--output", type=Path, help="Summary JSON path. The raw JSONL uses the same stem.")
    parser.add_argument("--smoke", type=Path, help="Required Dev smoke summary for the Test response run.")
    parser.add_argument("--isolated-neo4j-uri")
    args = parser.parse_args()
    if args.stage != "lock" and (args.output is None or args.output.suffix != ".json"):
        parser.error("Provide --output with a .json extension")
    if args.stage == "response" and args.smoke is None:
        parser.error("Provide --smoke from the locked Dev run")
    retriever = Retriever(DATA_DIR / "corpus")
    questions, labels = validate_data(retriever)
    # The config is fixed in the manifest. Record the prior commit and hash effective code, including local edits.
    uri = args.isolated_neo4j_uri
    if args.stage != "lock":
        locked = read_json(LOCK)
        uri = locked["snapshot"]["retrieval"]["isolated_neo4j_uri"]
        if args.isolated_neo4j_uri and uri != args.isolated_neo4j_uri:
            parser.error("Neo4j URI differs from the lock")
    snapshot = lock_snapshot(retriever, uri)
    if args.stage == "lock":
        dump(LOCK, {"schema_version": 1, "locked_at_utc": datetime.now(timezone.utc).isoformat(),
                    "base_commit": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
                    "snapshot": snapshot})
        print(snapshot["benchmark_sha256"])
        return
    # Local environment defaults are recorded, but are not used by the evaluated isolated profiles.
    snapshot["configured_runtime_at_lock"] = locked["snapshot"]["configured_runtime_at_lock"]
    require(locked["snapshot"] == snapshot, "Benchmark inputs or implementation differ from the lock")
    if args.stage == "response":
        checked_smoke(args.smoke, snapshot["benchmark_sha256"])

    dev = [q for q in questions if q["split"] == "dev"]
    test = [q for q in questions if q["split"] == "test"]
    cases = {c["qid"]: c for c in labels["cases"]}
    raw = args.output.with_suffix(".jsonl")
    require(not args.output.exists() and not raw.exists(), "Output paths already exist")
    stage = args.stage
    details = {}
    if stage == "retrieval":
        svc, _ = build_benchmark_services(uri, "runtime_allowlist")
        with closing(svc.db):
            try:
                if uri:
                    details["kg_server"] = svc.kg.driver.get_server_info().agent
                ranking = svc.coordinator.agents["knowledge"].ranking
                try:
                    vector = ranking.vector
                    details["vector_backend"] = "faiss" if vector.faiss_index is not None else "numpy"
                    details["truncated_chunks"] = vector.truncated_chunks
                except (ImportError, OSError, RuntimeError, ValueError, AttributeError) as exc:
                    details["vector_error"] = type(exc).__name__
                rows = emit_rows(raw, retrieval_rows(ranking, questions, dev),
                                 lambda row: score_retrieval(row, cases[row["qid"]], labels))
            finally:
                svc.coordinator.shutdown()
                if hasattr(svc.kg, "close"):
                    svc.kg.close()
        summary = {split: summarize_retrieval([r for r in rows if r["split"] == split])
                   for split in ("dev", "test")}
    else:
        def responses():
            if stage == "runtime":
                for profile in ("runtime_default_local", "runtime_allowlist"):
                    svc, _ = build_benchmark_services(uri, profile)
                    with closing(svc.db):
                        yield from response_rows(svc, questions, profile)
                return
            svc, provider = build_benchmark_services(uri, "research")
            selected = dev if stage == "dev_smoke" else test
            details["provider_configured"] = provider.available
            with closing(svc.db):
                if uri:
                    details["kg_server"] = svc.kg.driver.get_server_info().agent
                svc.coordinator.agents["chatbot"].rag = ResearchGeneration(
                    svc.retriever, provider, (q["question"] for q in selected)
                )
                yield from response_rows(svc, selected, "research")
            details["provider_stop_reason"] = provider.stop_reason

        rows = emit_rows(raw, responses(), lambda row: score_response(row, cases[row["qid"]]))
        summary = summarize_responses(rows)
    dump(args.output, {"stage": stage, "run_at_utc": datetime.now(timezone.utc).isoformat(),
                       "system": platform.platform(), "python": platform.python_version(),
                       "benchmark_sha256": snapshot["benchmark_sha256"], "lock_sha256": text_sha(LOCK),
                       "raw_sha256": text_sha(raw), "rows": len(rows), "details": details, "summary": summary})
    print(f"{stage}: {len(rows)} rows, {args.output}")


if __name__ == "__main__":
    main()
