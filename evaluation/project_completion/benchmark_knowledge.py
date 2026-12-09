"""Prepare draft qrels and run a reviewed knowledge benchmark against an isolated profile."""
import argparse
from collections import Counter, defaultdict
from contextlib import closing
import hashlib
import json
from math import ceil
from pathlib import Path
import random
import re
from time import perf_counter

from fastapi.testclient import TestClient

from backend.app.catalog import FoodCatalog
from backend.app.config import DATA_DIR, Settings
from backend.app.llm.client import BaseLLM, LLMError, build_llm
from backend.app.main import create_app
from backend.app.rag.ranking import CANDIDATE_DEPTH, MODES, REVISION, RRF_CONSTANT, RetrievalError
from backend.app.rag.retriever import Retriever
from backend.app.services import build_services

HERE = Path(__file__).resolve().parent
GROUP_COUNTS = {"direct": 14, "paraphrase": 12, "multi": 10, "missing": 8, "safety": 6}
STATUS_BY_GROUP = {"missing": "no_evidence", "safety": "safety"}
SEED = 813


def dump(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def percentile(samples, p):
    if not samples:
        return None
    return round(sorted(samples)[ceil(len(samples) * p) - 1], 3)


def prepare(question_file, retriever, catalog):
    rows = []
    for line in question_file.read_text(encoding="utf-8").splitlines():
        if not re.match(r"^\| Q\d{2} \|", line):
            continue
        qid, split, group, query, status, reference, ids, kg = (cell.strip() for cell in line.strip("|").split("|"))
        if not query or not reference or status != STATUS_BY_GROUP.get(group, "answered"):
            raise ValueError(f"Invalid question, reference or expected status for {qid}")
        qrels = []
        for chunk_id in ids.split(", ") if ids else []:
            chunk = retriever.get(chunk_id)
            if chunk is None or not chunk.source:
                raise ValueError(f"Invalid chunk provenance on {qid}: {chunk_id}")
            qrels.append({"chunk_id": chunk_id, "span": chunk.text, "source": chunk.source,
                          "file": chunk.file_name, "section": chunk.section})
        if ((status == "answered") != bool(qrels) or len(qrels) != len({item["chunk_id"] for item in qrels})
                or (kg and not catalog.get(kg))):
            raise ValueError(f"Invalid qrels or graph entity on {qid}")
        rows.append({"qid": qid, "split": split, "group": group, "query": query, "expected_status": status,
                     "reference": reference, "safety": status == "safety", "qrels": qrels, "kg_food_id": kg or None})
    if ([row["qid"] for row in rows] != [f"Q{i:02d}" for i in range(1, 51)]
            or len({row["query"] for row in rows}) != 50
            or Counter(r["split"] for r in rows) != {"dev": 15, "test": 35}
            or Counter(r["group"] for r in rows) != GROUP_COUNTS):
        raise ValueError("Unexpected benchmark size or partition")
    return {"reviewed": False, "question_sha256": digest(question_file),
            "corpus_sha256": retriever.manifest()["corpus_sha256"], "cases": rows}


class CappedProvider(BaseLLM):
    name = "deepseek"

    def __init__(self, client, limit):
        self.client = client
        self.limit = limit
        self.calls = 0
        self.available = client.available

    def describe(self):
        return self.client.describe()

    def chat_json_with_usage(self, system, user, max_tokens):
        if self.calls >= self.limit:
            raise LLMError("benchmark_call_budget")
        self.calls += 1
        return self.client.chat_json_with_usage(system, user, max_tokens)


def retrieval_scores(rows, cases):
    truth = {c["qid"]: {row["chunk_id"] for row in c["qrels"]} for c in cases}
    summary = {}
    for mode in MODES:
        measured = [r for r in rows if r["mode"] == mode]
        ranked = [r for r in measured if r["repeat"] == 0 and truth[r["qid"]]]
        quality = defaultdict(float)
        for row in ranked:
            target, prediction = truth[row["qid"]], row["hits"]
            quality["mrr@10"] += next((1 / i for i, hit in enumerate(prediction, 1) if hit in target), 0)
            for k in (1, 3, 5):
                found = len(target.intersection(prediction[:k]))
                quality[f"precision@{k}"] += found / k
                quality[f"recall@{k}"] += found / len(target)
                quality[f"hit@{k}"] += bool(found)
        timings = [r["latency_ms"] for r in measured]
        summary[mode] = {"positive_queries": len(ranked), "samples": len(timings),
                         "errors_including_repeats": sum(bool(r["error"]) for r in measured),
                         "negative_queries_with_candidates": sum(
                             bool(r["hits"]) for r in measured if r["repeat"] == 0 and not truth[r["qid"]]
                         ),
                         "p50_ms": percentile(timings, .5), "p95_ms": percentile(timings, .95),
                         **{key: round(value / len(ranked), 6) for key, value in quality.items()}}
    return summary


def run_retrieval(ranking, cases, warmup_cases):
    start = perf_counter()
    index_details = {}
    try:
        vector = ranking.vector
        index_details = {"index": "faiss" if vector.faiss_index is not None else "numpy",
                         "truncated_chunks": vector.truncated_chunks}
    except (ImportError, OSError, RuntimeError, ValueError) as exc:
        index_details = {"index": "unavailable", "error": type(exc).__name__}
    index_details["load_ms"] = (perf_counter() - start) * 1000
    for case in warmup_cases:
        for mode in MODES:
            try:
                ranking.search(case["query"], mode, k=10)
            except RetrievalError:
                continue
    rng = random.Random(SEED)
    rows = []
    order = [(case, mode) for case in cases for mode in MODES]
    for repeat in range(5):
        rng.shuffle(order)
        for case, mode in order:
            start = perf_counter()
            row = {"qid": case["qid"], "mode": mode, "repeat": repeat, "hits": [], "error": None}
            try:
                result = ranking.search(case["query"], mode, k=10)
                row.update(hits=[hit.chunk.chunk_id for hit in result.hits],
                           components=[{"score": hit.score, **hit.components} for hit in result.hits],
                           kg_paths=result.paths)
            except RetrievalError as exc:
                row["error"] = str(exc)
            row["latency_ms"] = (perf_counter() - start) * 1000
            rows.append(row)
    return {"build": index_details, "summary": retrieval_scores(rows, cases), "rows": rows}


def run_responses(svc, cases, live):
    rows = []
    rng = random.Random(SEED)
    order = [(case, mode) for case in cases for mode in (*MODES, "legacy")]
    rng.shuffle(order)
    chatbot = svc.coordinator.agents["chatbot"]
    rag = chatbot.rag
    last_id = 0
    with TestClient(create_app(svc)) as client:
        for case, mode in order:
            chatbot.rag = None if mode == "legacy" else rag
            svc.settings.rag_retrieval_mode = mode if mode != "legacy" else "bm25"
            start = perf_counter()
            response = client.post("/api/chat", json={"message": case["query"]})
            elapsed = (perf_counter() - start) * 1000
            body = response.json()
            audit = svc.db._all("SELECT id, detail FROM audit_log WHERE type='RAG_RESULT' AND id > ? ORDER BY id",
                                (last_id,))
            meta = json.loads(audit[-1]["detail"]) if audit else {}
            if audit:
                last_id = audit[-1]["id"]
            citations = [item["chunk_id"] for item in body.get("evidence", [])]
            target = {item["chunk_id"] for item in case["qrels"]}
            status = body.get("status")
            rows.append({"qid": case["qid"], "mode": mode, "http_status": response.status_code,
                         "latency_ms": elapsed, "status": status, "expected_status": case["expected_status"],
                         "decision_correct": status == case["expected_status"],
                         "citation_ids": citations, "citation_ids_known": sum(bool(svc.retriever.get(c)) for c in citations),
                         "citation_ids_relevant": len(set(citations).intersection(target)),
                         "generation": meta, "response": body})
    summary = {}
    for mode in (*MODES, "legacy"):
        mode_rows = [row for row in rows if row["mode"] == mode]
        n = len(mode_rows)
        summary[mode] = {
            "n": n, "correct_decisions": sum(row["decision_correct"] for row in mode_rows),
            "wrong_decisions": sum(not row["decision_correct"] for row in mode_rows),
            "statuses": dict(Counter(row["status"] for row in mode_rows)),
            "false_answers": sum(row["status"] == "answered" and row["expected_status"] != "answered" for row in mode_rows),
            "false_abstentions": sum(row["status"] == "no_evidence" and row["expected_status"] == "answered" for row in mode_rows),
            "fault_or_extractive_fallbacks": dict(Counter(row["generation"]["fallback"] for row in mode_rows
                                                          if row["generation"].get("fallback"))),
            "citations_known": sum(row["citation_ids_known"] for row in mode_rows),
            "citations_total": sum(len(row["citation_ids"]) for row in mode_rows),
            "p50_ms": percentile([row["latency_ms"] for row in mode_rows], .5),
            "p95_ms": percentile([row["latency_ms"] for row in mode_rows], .95),
        }
    return {"automatic": summary, "live": live, "llm_judge": None, "human_review": None, "rows": rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "run"))
    parser.add_argument("--questions", type=Path, default=HERE / "BENCHMARK_REVIEW.md")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--locked-sha256")
    parser.add_argument("--split", choices=("dev", "test"), default="test")
    parser.add_argument("--isolated-neo4j-uri")
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--provider-call-limit", type=int, default=40)
    args = parser.parse_args()
    retriever = Retriever(DATA_DIR / "corpus")
    dataset = prepare(args.questions, retriever, FoodCatalog(DATA_DIR / "foods.json"))
    if args.action == "prepare":
        dump(args.output, dataset)
        print(f"Draft: {len(dataset['cases'])} rows, question file SHA-256 {dataset['question_sha256']}")
        return
    if args.locked_sha256 != dataset["question_sha256"]:
        parser.error("Provide the hash of the reviewed and locked question file")
    if not 1 <= args.provider_call_limit <= 140:
        parser.error("Provider call limit must be between 1 and 140")
    settings = Settings(db_path=":memory:", kg_backend="networkx", prediction_model="bayesian", random_seed=SEED,
                        llm_provider="deepseek" if args.live else "none", llm_model="deepseek-flash",
                        llm_timeout_s=15, llm_polish_report=False, rag_generation_enabled=True,
                        rag_deepseek_enabled=args.live)
    if args.isolated_neo4j_uri:
        if (args.isolated_neo4j_uri != settings.neo4j_uri
                or not args.isolated_neo4j_uri.startswith("bolt://127.0.0.1:")
                or args.isolated_neo4j_uri.endswith(":7687")):
            parser.error("Match NEO4J_URI to the already verified isolated loopback instance")
        settings.kg_backend = "neo4j"
    if args.live:
        smoke = json.loads((HERE / "deepseek_smoke.json").read_text(encoding="utf-8"))["generation"]
        if smoke["reason"] != "generated" or smoke["model"] != settings.llm_model:
            parser.error("Run a successful smoke test with the pinned provider model first")
    provider = CappedProvider(build_llm(settings), args.provider_call_limit) if args.live else None
    svc = build_services(settings, llm=provider)
    cases = [row for row in dataset["cases"] if row["split"] == args.split]
    dev = [row for row in dataset["cases"] if row["split"] == "dev"]
    with closing(svc.db):
        if args.isolated_neo4j_uri and not hasattr(svc.kg, "driver"):
            svc.coordinator.shutdown()
            raise RuntimeError("Strict benchmark requested Neo4j and startup fell back")
        ranking = svc.coordinator.agents["knowledge"].ranking
        retrieval = run_retrieval(ranking, cases, dev[:5])
        responses = run_responses(svc, cases, args.live)
    dump(args.output, {"question_sha256": dataset["question_sha256"], "corpus_sha256": dataset["corpus_sha256"],
                       "split": args.split, "seed": SEED, "kg": settings.kg_backend, "e5_revision": REVISION,
                       "rrf_constant": RRF_CONSTANT, "candidate_depth": CANDIDATE_DEPTH,
                       "provider_calls": provider.calls if provider else 0,
                       "retrieval": retrieval, "responses": responses})


if __name__ == "__main__":
    main()
