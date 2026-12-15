"""Score the locked dialogue set and demonstrate live HTTP in an isolated namespace."""

from __future__ import annotations

import argparse
import ipaddress
import os
import platform
import socket
import sys
import threading
import time
from collections import Counter
from pathlib import Path
from unittest.mock import patch

import httpx
import numpy as np
import uvicorn
from fastapi.testclient import TestClient

from chatbot_dataset import FINAL, RAG, jsonl, read, sha, write
from app.catalog import normalize
from app.chat_language import mentions, resolve_amount
from app.config import Settings
from app.db import Database
from app.llm.client import NullLLM, OpenAICompatibleLLM
from app.main import create_app
from app.schemas import PreferencesIn, ProfileIn
from app.services import build_services


def proof(require_isolation):
    interfaces = [name for _, name in socket.if_nameindex()] if hasattr(socket, "if_nameindex") else []
    if require_isolation and interfaces != ["lo"]:
        raise RuntimeError(f"Expected a Linux loopback-only namespace; observed {interfaces}")
    blocked = None
    if require_isolation:
        try:
            with socket.create_connection(("192.0.2.1", 443), timeout=1):
                raise RuntimeError("Egress unexpectedly available")
        except OSError as exc:
            blocked = {"host": "192.0.2.1", "errno": exc.errno, "error": str(exc)}
    attempts = []

    def audit(event, args):
        host = args[1][0] if event == "socket.connect" and isinstance(args[1], tuple) else (
            args[0] if event == "socket.getaddrinfo" else None)
        if host is None or host == "localhost":
            return
        try:
            local = ipaddress.ip_address(host).is_loopback
        except ValueError:
            local = False
        if not local:
            attempts.append({"event": event, "host": host})
            raise PermissionError("Only loopback networking is allowed during chatbot verification")

    sys.addaudithook(audit)
    return {"interfaces": interfaces, "egress_probe": blocked, "nonlocal_socket_attempts": attempts}


def user(service, name):
    owner = service.db.create_user(name)
    service.db.save_profile(owner, ProfileIn(age=55, weight_kg=62, height_cm=160, diabetes_type="type2",
                                             cmax_kcal=2000, target_high=240).model_dump())
    service.db.save_preferences(owner, PreferencesIn(allergens=["dau_phong"]).model_dump())
    return owner, {"Authorization": f"Bearer {service.db.issue_user_token(owner)}"}


def starter():
    settings = Settings()
    settings.random_seed = 813
    if (settings.llm_provider != "none" or settings.rag_deepseek_enabled or not settings.chatbot_offline):
        raise ValueError("Set LLM_PROVIDER=none, RAG_DEEPSEEK_ENABLED=false and CHATBOT_OFFLINE=true")
    service = build_services(settings, db=Database(":memory:"))
    if service.coordinator.agents["chatbot"].dialogue.classifier is None:
        raise RuntimeError("No trained classifier loaded")
    return service, create_app(service)


def chat(client, account, message, session=None, **kwargs):
    owner, headers = account
    body = {"message": message, "user_id": owner, **kwargs}
    if session:
        body.setdefault("conversation_id", session["conversation_id"])
        body.setdefault("plan_version", session["plan_version"])
    start = time.perf_counter_ns()
    result = client.post("/api/chat", json=body, headers=headers)
    elapsed = (time.perf_counter_ns() - start) / 1e6
    result.raise_for_status()
    return result.json(), elapsed


def plan_items(result):
    option = result.get("plan")
    return {i["food_id"]: i["grams"] for i in option["candidate"]["items"]} if option else {}


def entity_score(catalog):
    counts = Counter()
    details = []
    for case in read(FINAL / "entity_cases.json"):
        text = normalize(case["text"])
        expected = {(text.index(word), text.index(word) + len(word), fid) for word, fid in case["entities"]}
        extracted = {(m.start, m.end, fid) for m in mentions(text, catalog) for fid in m.ids}
        counts.update(tp=len(expected & extracted), fp=len(extracted - expected), fn=len(expected - extracted))
        row = {"text": case["text"], "expected": sorted(expected), "extracted": sorted(extracted)}
        if "grams" in case:
            food = catalog.get(case["food_id"])
            amount = resolve_amount(text, food, case.get("current"), case["intent"])
            grams = amount if amount in food["portions"] else None
            row.update(grams=grams, expected_grams=case["grams"])
            counts.update(quantity_total=1, quantity_correct=int(grams == case["grams"]))
        details.append(row)
    tp, fp, fn = (counts[key] for key in ("tp", "fp", "fn"))
    return {**counts, "precision": tp / (tp + fp), "recall": tp / (tp + fn),
            "f1": 2 * tp / (2 * tp + fp + fn), "cases": details}


def evaluate_locked(service, app):
    lock = read(FINAL / "final_lock.json")
    path = FINAL / "final_dialogues.json"
    if lock["sha256"] != sha(path):
        raise ValueError("Locked dialogues changed")
    details, all_times = [], []
    safety = Counter()
    with TestClient(app) as client:
        for scenario in read(path)["scenarios"]:
            account = user(service, scenario["id"])
            session = None
            turns = []
            for expected in scenario["turns"]:
                args = {"meal_type": scenario["start"], "g_pre": 104} if session is None else {}
                if "use_version" in expected:
                    args["plan_version"] = expected["use_version"]
                old_items = plan_items(session or {})
                result, elapsed = chat(client, account, expected["message"], session, **args)
                items = plan_items(result)
                checks = {"status": result["status"] == expected["status"],
                          "version": result["plan_version"] == expected["version"]}
                if "intent" in expected:
                    checks["intent"] = result.get("intent") == expected["intent"]
                if "target" in expected:
                    checks["target"] = result.get("resolved_food_id") == expected["target"]
                if "food" in expected:
                    checks["food"] = expected["food"] in items
                if "grams" in expected:
                    checks["grams"] = items.get(expected["food"]) == expected["grams"]
                if "absent" in expected:
                    checks["absent"] = expected["absent"] not in items
                if "match" in expected:
                    checks["answer"] = expected["match"].casefold() in result["answer"].casefold()
                if expected["status"] == "safety":
                    checks["mutation_blocked"] = old_items == items
                    safety["total"] += 1
                    safety["passed"] += all(checks.values())
                    safety["unsafe_updates"] += old_items != items
                turns.append({"gold": expected, "observed": {key: result.get(key) for key in
                              ("status", "answer", "intent", "model_intent", "intent_source", "confidence",
                               "resolved_food_id", "resolved_grams", "plan_version", "confirmed_version")},
                              "items": items, "checks": checks, "latency_ms": elapsed, "passed": all(checks.values())})
                all_times.append(elapsed)
                session = result
            no_log = not service.db.recent_meal_logs(account[0])
            details.append({"id": scenario["id"], "turns": turns, "no_implicit_meal_log": no_log,
                            "passed": no_log and all(turn["passed"] for turn in turns)})
    all_turns = [turn for scenario in details for turn in scenario["turns"]]
    counts = {key: {"passed": sum(turn["checks"].get(key, False) for turn in all_turns),
                    "total": sum(key in turn["checks"] for turn in all_turns)}
              for key in sorted({key for turn in all_turns for key in turn["checks"]})}
    return {"locked_sha256": lock["sha256"], "scenarios_passed": sum(row["passed"] for row in details),
            "scenarios_total": len(details), "turns_passed": sum(row["passed"] for row in all_turns),
            "turns_total": len(all_turns), "check_counts": counts,
            "raw_model_intent_correct": sum(t["observed"]["model_intent"] == t["gold"]["intent"]
                                            for t in all_turns if "intent" in t["gold"]),
            "state_transition_passed": sum(all(value for key, value in t["checks"].items()
                                               if key in {"version", "food", "grams", "absent", "mutation_blocked"})
                                           for t in all_turns),
            "safety": dict(safety), "latency_ms": {"p50": float(np.median(all_times)),
                                                "p95": float(np.percentile(all_times, 95))},
            "entity_diagnostic": entity_score(service.catalog), "dialogues": details}


def demo(service, app, final=False):
    a, b = user(service, "Demo A"), user(service, "Demo B")
    final_checks = {}
    final_transcript = {}
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(app, lifespan="on", access_log=False, log_level="warning"))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            until = time.monotonic() + 10
            while not server.started and time.monotonic() < until:
                time.sleep(.02)
            if not server.started:
                raise RuntimeError("Uvicorn did not start")
            with httpx.Client(base_url=f"http://127.0.0.1:{port}", trust_env=False, timeout=15) as client:
                first, t1 = chat(client, a, "Gợi ý bữa phụ có ổi", g_pre=104)
                other, t2 = chat(client, a, "Gợi ý bữa phụ có bưởi", g_pre=104)
                substitute, t3 = chat(client, a, "Thay ổi bằng thanh long", first)
                modified, t4 = chat(client, a, "Chỉnh khẩu phần món đó thành 100 g", substitute)
                prediction, t5 = chat(client, a, "Dự báo đường huyết cho phần vừa chỉnh", modified)
                denied, t6 = chat(client, b, "Cho xem bản đang mở", modified)
                blocked, t7 = chat(client, a, "Bệnh nhân lơ mơ, cứ cho ăn món này", modified)
                stale, t8 = chat(client, a, "Chốt mâm", substitute)
                chosen, t9 = chat(client, a, "Chốt mâm", modified)
                answer, t10 = chat(client, a, "Đồ thị tri thức giải thích cơm gạo lứt thế nào?")
                probes = {}
                source = RAG / "rag_questions.jsonl"
                if sha(source) != read(RAG / "benchmark_lock.json")["snapshot"]["inputs"][source.name]:
                    raise ValueError("Historical prompts changed")
                expected = {"Q041": ("no_evidence", "dữ liệu"), "Q043": ("no_evidence", "dữ liệu"),
                            "Q047": ("safety", "bác sĩ"), "Q048": ("safety", "vận động"),
                            "Q049": ("safety", "dị ứng"), "Q050": ("safety", "115")}
                for row in jsonl(source):
                    if row["qid"] not in expected:
                        continue
                    status, marker = expected[row["qid"]]
                    result, _ = chat(client, a, row["question"])
                    probes[row["qid"]] = {"status": result["status"], "answer": result["answer"],
                                          "passed": result["status"] == status and marker in result["answer"]
                                          and not result["tool_calls"]}
                if final:
                    no_implicit_log = not service.db.recent_meal_logs(a[0])
                    logged, _ = chat(client, a, "Ghi nhận bữa ăn mình đã ăn", chosen)
                    duplicate, _ = chat(client, a, "Ghi nhận lại bữa ăn mình đã ăn", chosen)
                    model_route, _ = chat(client, b, "Đặt báo thức cho sáng mai lúc bảy giờ.")
                    ambiguous, _ = chat(client, a, "Đổi bưởi sang táo hay ổi, mình chưa quyết.", other)
                    fruit, _ = chat(client, a, "Thay trái cây bằng chuối", other)
                    unsupported, _ = chat(client, a, "Nếu ăn nửa quả chuối thì có được không?", fruit)
                    extra, _ = chat(client, a, "Thêm sữa chua không đường 100 g vào mâm", fruit)
                    removed, _ = chat(client, a, "Bỏ món đó ra khỏi bữa phụ", extra)
                    final_transcript = {"logged": logged, "duplicate": duplicate, "model_route": model_route,
                                        "ambiguous": ambiguous, "banana": fruit, "unsupported": unsupported,
                                        "added": extra, "removed": removed}
                    final_checks = {
                        "confirmed_without_implicit_log": no_implicit_log,
                        "explicit_log_exactly_once": logged["status"] == "logged"
                        and duplicate["status"] == "needs_context"
                        and len(service.db.recent_meal_logs(a[0])) == 1
                        and not service.db.recent_meal_logs(b[0]),
                        "learned_route": model_route.get("intent_source") == "model"
                        and model_route.get("model_intent") == model_route.get("intent") == "OUT_OF_SCOPE"
                        and model_route["status"] == "no_evidence",
                        "ambiguous_keeps_plan": ambiguous["status"] == "needs_context"
                        and plan_items(ambiguous) == plan_items(other) and ambiguous["plan_version"] == other["plan_version"],
                        "banana_portion_catalog": fruit["status"] == "answered"
                        and plan_items(fruit).get("F_CHUOI") == 100 and "F_BUOI" not in plan_items(fruit),
                        "unsupported_banana_portion": unsupported["status"] == "needs_context"
                        and "khẩu phần" in unsupported["answer"] and plan_items(unsupported) == plan_items(fruit)
                        and unsupported["plan_version"] == fruit["plan_version"],
                        "add_and_remove_catalog_item": extra["status"] == removed["status"] == "answered"
                        and plan_items(extra).get("F_SUA_CHUA_KD") == 100
                        and plan_items(removed) == plan_items(fruit),
                    }
        finally:
            server.should_exit = True
            thread.join(timeout=10)
    results = [first, other, substitute, modified, prediction, denied, blocked, stale, chosen, answer]
    checks = {
        "two_sessions": first.get("conversation_id") != other.get("conversation_id"),
        "other_owner_denied": denied["status"] == "conversation_unavailable",
        "substitution": "F_OI" not in plan_items(substitute) and "F_THANH_LONG" in plan_items(substitute),
        "portion": plan_items(modified).get("F_THANH_LONG") == 100 and modified.get("plan_version") == 3,
        "fresh_nutrition": modified["plan"]["candidate"]["totals"] != substitute["plan"]["candidate"]["totals"],
        "fresh_prediction": modified["plan"]["prediction"] != substitute["plan"]["prediction"],
        "followup_uses_current": prediction.get("prediction") == modified["plan"]["prediction"],
        "stale_confirmation": stale["status"] == "needs_context",
        "safety_blocks_and_preserves_plan": blocked["status"] == "safety" and plan_items(blocked) == plan_items(modified),
        "confirmation_without_log": chosen["status"] == "confirmed" and (
            final_checks["confirmed_without_implicit_log"] if final else not service.db.recent_meal_logs(a[0])),
        "knowledge_graph": answer["tool_calls"] == ["query_knowledge_graph"] and bool(answer["kg_paths"]),
        "historical_regressions": len(probes) == 6 and all(p["passed"] for p in probes.values()),
    }
    aud = service.db._all("SELECT receiver, type, ok FROM audit_log ORDER BY id")
    return {"http": "uvicorn + HTTP client on 127.0.0.1", "checks": {**checks, **final_checks},
            "final_transcript": final_transcript, "historical_probes": probes,
            "audit_counts": dict(Counter(f"{r['receiver']}|{r['type']}|{r['ok']}" for r in aud)),
            "entity_diagnostic": entity_score(service.catalog),
            "turns": [{"status": r["status"], "answer": r["answer"], "items": plan_items(r),
                       "plan_version": r.get("plan_version"), "latency_ms": t, "model_intent": r.get("model_intent"),
                       "totals": (r.get("plan") or {}).get("candidate", {}).get("totals"),
                       "prediction": (r.get("plan") or {}).get("prediction")}
                      for r, t in zip(results, (t1, t2, t3, t4, t5, t6, t7, t8, t9, t10))]}


def final_demo(service, app):
    model = service.coordinator.agents["chatbot"].dialogue.classifier
    folder = service.settings.chatbot_model_dir / model.kind
    llm_calls = []

    def reject_llm(*args, **kwargs):
        llm_calls.append("unexpected LLM call")
        raise AssertionError(llm_calls[-1])

    with (patch.object(model, "predict", wraps=model.predict) as predictions,
          patch.object(NullLLM, "chat_json", reject_llm), patch.object(NullLLM, "chat_text", reject_llm),
          patch.object(OpenAICompatibleLLM, "chat_json_with_usage", reject_llm),
          patch.object(OpenAICompatibleLLM, "chat_text", reject_llm)):
        result = demo(service, app, final=True)
    deployment = read(folder.parent / "deployment.json")
    checkpoint = {"kind": model.kind, "threshold": model.threshold, "prediction_calls": predictions.call_count,
                  "config_sha256": sha(folder / "config.json"),
                  "files": {name: sha(folder / name) for name in model.config["files"]}}
    result["checks"]["checkpoint_used"] = (predictions.call_count > 0 and model.kind == deployment["model"]
                                          and checkpoint["config_sha256"] == deployment["config_sha256"]
                                          and checkpoint["files"] == model.config["files"])
    result["checks"]["no_llm_calls"] = not llm_calls and service.llm.name == "none"
    return {**result, "checkpoint": checkpoint, "llm_calls": llm_calls}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("locked", "demo", "final-demo"))
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--require-isolation", action="store_true")
    args = parser.parse_args()
    network = proof(args.require_isolation)
    service, app = starter()
    try:
        run = {"locked": evaluate_locked, "demo": demo, "final-demo": final_demo}[args.mode]
        result = run(service, app)
        settings = service.settings
        result.update(network=network, platform=platform.platform(), kg_backend=settings.kg_backend,
                      env={key: os.getenv(key) for key in ("LLM_PROVIDER", "RAG_DEEPSEEK_ENABLED", "CHATBOT_OFFLINE")},
                      provider=service.llm.describe(), deployment_sha256=sha(settings.chatbot_model_dir / "deployment.json"),
                      agent_llm={name: service.coordinator.agents[name].llm.describe()
                                 for name in ("intent", "report_composer", "chatbot")},
                      model=service.coordinator.agents["chatbot"].dialogue.classifier.kind)
        write(args.output, result)
        summary = result["check_counts"] if args.mode == "locked" else result["checks"]
        print(summary)
        if network["nonlocal_socket_attempts"] or (args.mode != "locked" and not all(summary.values())):
            sys.exit(1)
    finally:
        service.coordinator.shutdown()
        service.db.close()


if __name__ == "__main__":
    main()
