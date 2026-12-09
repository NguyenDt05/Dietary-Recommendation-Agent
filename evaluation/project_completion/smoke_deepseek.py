"""One DeepSeek call from anonymous fixture chat with public, digest-checked context."""
import argparse
import json
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter

from fastapi.testclient import TestClient

from backend.app.config import Settings
from backend.app.main import create_app
from backend.app.services import build_services

QUESTION = "Phương pháp đĩa ăn chia đĩa thế nào?"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--model", default="deepseek-flash")
    args = parser.parse_args()
    settings = Settings(db_path=":memory:", kg_backend="networkx", prediction_model="bayesian",
                        llm_provider="deepseek", llm_model=args.model,
                        rag_generation_enabled=True, rag_deepseek_enabled=True,
                        rag_retrieval_mode="bm25", llm_timeout_s=15, llm_polish_report=False)
    svc = build_services(settings)
    with closing(svc.db), TestClient(create_app(svc)) as client:
        start = perf_counter()
        response = client.post("/api/chat", json={"message": QUESTION})
        elapsed_ms = (perf_counter() - start) * 1000
        audit = svc.db._all("SELECT detail FROM audit_log WHERE type = 'RAG_RESULT'")
        meta = json.loads(audit[0]["detail"]) if audit else {}
        output = {"completed_at_utc": datetime.now(timezone.utc).isoformat(),
                  "question": QUESTION, "http_status": response.status_code, "latency_ms": elapsed_ms,
                  "response": response.json(), "generation": meta}
    args.output.write_text(json.dumps(output, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"DeepSeek smoke: {meta.get('reason')}, fallback={meta.get('fallback')}, usage={meta.get('usage')}")
    if meta.get("reason") != "generated":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
