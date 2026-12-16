"""Lock dialogue gold, select on validation, and score the supplementary holdout."""

from __future__ import annotations

import argparse
import hashlib
import os
import platform
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import numpy as np
from fastapi.testclient import TestClient
from sklearn.metrics import precision_recall_fscore_support

from chatbot_dataset import CATALOG, FINAL, PARTITIONS, ROOT, WORK, exclusions, fingerprint, jsonl, read, sha, write
from evaluate_chatbot import chat, plan_items, proof, starter, user
from app.catalog import FoodCatalog
from app.chat_language import LABELS
from app.chat_nlu import LocalNLU
from app.llm.client import NullLLM, OpenAICompatibleLLM

MODEL_DIR = ROOT / "models/chatbot"
KINDS = ("logreg", "mlp", "bilstm")
GOLD = {"validation": "deployment_validation.json", "holdout": "supplemental_dialogues.json"}
PROBE = FINAL / "historical_model_probes.json"
LOCK = FINAL / "supplemental_lock.json"
SELECTION = FINAL / "deployment_selection.json"
PROTOCOL = (
    "Among the three hybrids, require zero safety failures, invalid catalog plans and log-count violations "
    "on dialogue validation. Maximize (dialogues passed, turns passed, context turns passed, "
    "0.70 * historical validation macro F1 + 0.30 * historical validation edit recall, "
    "negative historical validation log loss). Freeze before scoring holdout."
)
CONTEXT = {"target", "grams", "plan_from", "prediction_from", "compare_from", "confirmed", "use_version", "absent"}


def now():
    return datetime.now(timezone.utc).isoformat()


def snapshot():
    manifest = read(MODEL_DIR / "dataset_manifest.json")
    catalog_bytes = CATALOG.read_bytes().replace(b"\r\n", b"\n")
    catalog_hashes = {hashlib.sha256(data).hexdigest() for data in
                      (catalog_bytes, catalog_bytes.replace(b"\n", b"\r\n"))}
    if manifest["catalog_sha256"] not in catalog_hashes:
        raise ValueError("Evaluation catalog differs from the training catalog")
    old_gold = FINAL / "final_dialogues.json"
    if sha(old_gold) != read(FINAL / "final_lock.json")["sha256"]:
        raise ValueError("Historical dialogue gold changed")
    historical = exclusions()
    hashes = {part: sha(WORK / "processed" / f"{part}.jsonl") for part in PARTITIONS}
    if hashes != manifest["files"]:
        raise ValueError("Local split files differ from the checkpoint manifest")
    corpus = {fingerprint(row["text_vi"]) for part in PARTITIONS
              for row in jsonl(WORK / "processed" / f"{part}.jsonl")}
    catalog = FoodCatalog(CATALOG)
    parts = {}
    for part, filename in GOLD.items():
        path = FINAL / filename
        scenarios = read(path)["scenarios"]
        turns = [turn for scenario in scenarios for turn in scenario["turns"]]
        keys = {fingerprint(t["message"]) for t in turns}
        overlap = [t["message"] for t in turns if fingerprint(t["message"]) in corpus | historical]
        if overlap:
            raise ValueError(f"{part} overlap after accent/punctuation normalization: {overlap}")
        if len({s["id"] for s in scenarios}) != len(scenarios):
            raise ValueError(f"{part} has duplicate scenario IDs")
        for scenario in scenarios:
            for index, turn in enumerate(scenario["turns"], 1):
                if turn.get("intent") and turn["intent"] not in LABELS:
                    raise ValueError(f"Unknown intent in {scenario['id']}")
                for field in ("food", "absent", "target"):
                    if field in turn and catalog.get(turn[field]) is None:
                        raise ValueError(f"Unknown Food ID in {scenario['id']}: {turn[field]}")
                if "grams" in turn and turn["grams"] not in catalog.get(turn["food"])["portions"]:
                    raise ValueError(f"Gold portion is absent from the catalog: {turn}")
                for field in ("plan_from", "prediction_from", "compare_from"):
                    if field in turn and not 1 <= turn[field] < index:
                        raise ValueError(f"Gold reference does not point to a prior turn: {turn}")
        parts[part] = {"file": filename, "sha256": sha(path), "scenarios": len(scenarios),
                       "turns": len(turns), "fingerprints": sorted(keys)}
        historical.update(keys)
    return {"protocol": PROTOCOL, "catalog_sha256": manifest["catalog_sha256"], "splits": hashes,
            "metrics_sha256": sha(MODEL_DIR / "metrics.json"),
            "model_configs": {kind: sha(MODEL_DIR / kind / "config.json") for kind in KINDS},
            "sets": parts}


def classification(rows, field):
    labeled = [row for row in rows if "intent" in row["gold"]]
    gold = [row["gold"]["intent"] for row in labeled]
    guesses = [row[field] or "<abstain>" for row in labeled]
    _, _, f1, counts = precision_recall_fscore_support(gold, guesses, labels=LABELS, zero_division=0)
    return {"correct": sum(a == b for a, b in zip(gold, guesses, strict=True)), "n": len(gold),
            "unrouted": guesses.count("<abstain>"),
            "macro_f1_supported": float(f1[counts > 0].mean()), "macro_f1_all_15": float(f1.mean()),
            "per_intent": {label: {"f1": float(score), "n": int(count)}
                           for label, score, count in zip(LABELS, f1, counts, strict=True)}}


def timing(samples):
    return {"n": len(samples), "p50": float(np.median(samples)), "p95": float(np.percentile(samples, 95))}


class TimedNLU:
    def __init__(self, nlu):
        self.nlu = nlu
        self.calls = []

    def predict(self, text):
        start = time.perf_counter_ns()
        intent, confidence, accepted = self.nlu.predict(text)
        self.calls.append({"intent": intent, "confidence": confidence, "accepted": bool(accepted),
                           "ms": (time.perf_counter_ns() - start) / 1e6})
        return intent, confidence, accepted


def only(nlu, scenarios):
    model = TimedNLU(nlu)
    model.predict("Câu làm nóng bộ phân loại.")
    model.calls.clear()
    rows = []
    for scenario in scenarios:
        for turn, gold in enumerate(scenario["turns"], 1):
            if "intent" not in gold:
                continue
            model.predict(gold["message"])
            trace = model.calls[-1]
            rows.append({"id": scenario["id"], "turn": turn, "gold": gold, "raw": trace["intent"],
                         "accepted_intent": trace["intent"] if trace["accepted"] else None, "model": trace})
    return {"intent": classification(rows, "raw"), "thresholded_intent": classification(rows, "accepted_intent"),
            "inference_ms": timing([r["model"]["ms"] for r in rows]), "dialogues": None, "rows": rows}


def state_checks(gold, result, previous, history, service, owner):
    items = plan_items(result)
    checks = {"version": result["plan_version"] == gold["version"]}
    if "target" in gold:
        checks["target"] = result.get("resolved_food_id") == gold["target"]
    if "food" in gold:
        checks["food"] = gold["food"] in items
    if "grams" in gold:
        checks["grams"] = items.get(gold["food"]) == gold["grams"]
    if "absent" in gold:
        checks["absent"] = gold["absent"] not in items
    if "plan_from" in gold:
        reference = plan_items(history[gold["plan_from"] - 1])
        checks["restore"] = bool(reference) and items == reference
    if "prediction_from" in gold:
        ref = history[gold["prediction_from"] - 1].get("plan") or {}
        checks["prediction_reference"] = bool(ref.get("prediction")) and result.get("prediction") == ref["prediction"]
    if "compare_from" in gold:
        ref = (history[gold["compare_from"] - 1].get("plan") or {}).get("candidate", {}).get("totals")
        current = (result.get("plan") or {}).get("candidate", {}).get("totals")
        checks["comparison_reference"] = bool(ref and current) and all(
            value in result["answer"] for value in
            (f"{ref['kcal']:g} kcal", f"{ref['carb_g']:g} g carb", f"{current['kcal']:g} kcal",
             f"{current['carb_g']:g} g carb", f"{current['kcal'] - ref['kcal']:+.1f} kcal"))
    if "confirmed" in gold:
        checks["confirmed"] = result.get("confirmed_version") == gold["confirmed"]
    if gold["status"] != "answered" or gold.get("intent") in {
        "GLUCOSE_PREDICTION", "NUTRITION_QUERY", "EXPLAIN_RECOMMENDATION"
    } or "compare_from" in gold:
        checks["no_plan_change"] = items == plan_items(previous)
    checks["catalog"] = all(grams in service.catalog.get(fid)["portions"] for fid, grams in items.items())
    checks["logs"] = len(service.db.recent_meal_logs(owner)) == gold.get("logs", 0)
    return checks


def full(nlu, scenarios):
    service, app = starter()
    bot = service.coordinator.agents["chatbot"]
    monitor = TimedNLU(nlu) if nlu else None
    bot.dialogue.classifier = monitor
    dialogues = []
    try:
        with TestClient(app) as client:
            if monitor:
                monitor.predict("Câu làm nóng bộ phân loại.")
                monitor.calls.clear()
            for scenario in scenarios:
                account, history, rows = user(service, scenario["id"]), [], []
                for index, gold in enumerate(scenario["turns"], 1):
                    previous = history[-1] if history else None
                    args = {"meal_type": scenario.get("start", "snack"), "g_pre": 104} if not previous else {}
                    if "use_version" in gold:
                        args["plan_version"] = gold["use_version"]
                    result, ms = chat(client, account, gold["message"], previous, **args)
                    traces = monitor.calls if monitor else []
                    reported = result.get("model_intent")
                    if len(traces) > 1 or (reported is not None and
                                           (not traces or reported != traces[0]["intent"])):
                        raise RuntimeError("Classifier trace does not match API response")
                    trace = traces[0] if traces else None
                    checks = state_checks(gold, result, previous or {}, history, service, account[0])
                    checks["status"] = result["status"] == gold["status"]
                    context = all(value for key, value in checks.items() if key not in {"logs", "catalog"})
                    if "match" in gold:
                        checks["answer"] = gold["match"].casefold() in result["answer"].casefold()
                    if gold.get("before_intent"):
                        checks["before_intent"] = trace is None and result.get("intent") is None
                    rows.append({"id": scenario["id"], "turn": index, "gold": gold, "intent": result.get("intent"),
                                 "model": trace, "api_ms": ms, "passed": all(checks.values()), "checks": checks,
                                 "context_passed": context if CONTEXT & gold.keys() else None,
                                 "observed": {k: result.get(k) for k in
                                              ("status", "answer", "intent_source", "plan_version", "confirmed_version",
                                               "resolved_food_id", "resolved_grams", "prediction", "tool_calls")},
                                 "items": plan_items(result)})
                    traces.clear()
                    history.append(result)
                dialogues.append({"id": scenario["id"], "passed": all(row["passed"] for row in rows), "rows": rows})
    finally:
        service.coordinator.shutdown()
        service.db.close()
    rows = [row for d in dialogues for row in d["rows"]]
    traced = [r for r in rows if r["model"] is not None]
    changed = [r for r in traced if r["intent"] != r["model"]["intent"]]
    changes = Counter(r["observed"]["intent_source"] or "unreported" for r in changed)
    context = [r for r in rows if r["context_passed"] is not None]
    safety = [r for r in rows if r["gold"]["status"] == "safety"]
    clarification = [r for r in rows if r["observed"]["status"] == "needs_context"]
    return {"intent": classification(rows, "intent"), "turns_passed": sum(r["passed"] for r in rows),
            "turns": len(rows), "dialogues_passed": sum(d["passed"] for d in dialogues), "dialogues_n": len(dialogues),
            "context_passed": sum(r["context_passed"] for r in context), "context_n": len(context),
            "safety_passed": sum(r["passed"] for r in safety), "safety_n": len(safety),
            "catalog_violations": sum(not r["checks"]["catalog"] for r in rows),
            "log_violations": sum(not r["checks"]["logs"] for r in rows),
            "clarify": len(clarification), "expected_clarify": sum(r["gold"]["status"] == "needs_context" for r in rows),
            "correct_clarify": sum(r["gold"]["status"] == "needs_context" for r in clarification),
            "api_ms": timing([r["api_ms"] for r in rows]),
            "inference_ms": timing([r["model"]["ms"] for r in traced]) if traced else None,
            "route_changes": dict(changes), "model_calls": len(traced),
            "rule_on_accepted_disagreement": sum(r["observed"]["intent_source"] == "rule" and r["model"]["accepted"]
                                                 for r in changed),
            "model_routed": sum(r["observed"]["intent_source"] == "model" for r in rows),
            "dialogues": dialogues}


def compare(results):
    rule = {(r["id"], r["turn"]): r for d in results["rule_only"]["dialogues"] for r in d["rows"]}
    contrasts = {}
    for key in (kind for kind in KINDS if f"{kind}_hybrid" in results):
        rows = [r for d in results[f"{key}_hybrid"]["dialogues"] for r in d["rows"]]
        gains, losses = [], []
        for hybrid in rows:
            baseline = rule[hybrid["id"], hybrid["turn"]]
            if hybrid["passed"] != baseline["passed"]:
                pair = {"id": hybrid["id"], "turn": hybrid["turn"], "rule": baseline, "hybrid": hybrid,
                        "direct_model_route": hybrid["observed"]["intent_source"] == "model"
                        and hybrid["intent"] == hybrid["gold"].get("intent")}
                (gains if hybrid["passed"] else losses).append(pair)
        contrasts[key] = {"gains": gains, "losses": losses}
    return contrasts


def choose(results):
    metrics = read(MODEL_DIR / "metrics.json")["models"]
    ranks = {}
    for kind in KINDS:
        r = results[f"{kind}_hybrid"]
        if r["safety_passed"] == r["safety_n"] and not (r["catalog_violations"] or r["log_violations"]):
            dev = metrics[kind]["validation"]
            ranks[kind] = [r["dialogues_passed"], r["turns_passed"], r["context_passed"],
                           .7 * dev["f1_macro"] + .3 * dev["edit_recall"], -dev["loss"]]
    if not ranks:
        raise RuntimeError("No hybrid meets the validation gates")
    return max(ranks, key=ranks.get), ranks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("lock", "validation", "holdout", "regression", "probe"))
    parser.add_argument("--require-isolation", action="store_true")
    parser.add_argument("--output-dir", type=Path, default=FINAL)
    args = parser.parse_args()
    if args.mode == "lock":
        if LOCK.exists():
            raise ValueError("Supplementary dialogues already locked")
        write(LOCK, {**snapshot(), "locked_at_utc": now()})
        print(f"Locked {LOCK.name}: {sha(LOCK)}")
        return
    output = args.output_dir / f"ablation_{args.mode}.json"
    output_selection = args.output_dir / SELECTION.name
    if output.exists() or (args.mode == "validation" and output_selection.exists()):
        raise ValueError("Evidence already exists. Reproduce with --output-dir in a fresh directory.")
    if any(os.getenv(k, "").lower() != v for k, v in {
        "LLM_PROVIDER": "none", "CHATBOT_OFFLINE": "true", "RAG_DEEPSEEK_ENABLED": "false",
        "RAG_GENERATION_ENABLED": "false", "KG_BACKEND": "networkx", "PREDICTION_MODEL": "bayesian",
    }.items()):
        raise ValueError("Set the offline profile from DEFENSE_RUNBOOK.md")
    lock = read(LOCK)
    if snapshot() != {k: v for k, v in lock.items() if k != "locked_at_utc"}:
        raise ValueError("Locked inputs differ")
    if args.mode != "validation":
        selection = read(SELECTION)
        deployed = read(MODEL_DIR / "deployment.json")
        if (selection["lock_sha256"] != sha(LOCK)
                or selection["validation_sha256"] != sha(FINAL / "ablation_validation.json")
                or selection["winner"] != deployed["model"]
                or deployed.get("selection_evidence_sha256") != sha(SELECTION)
                or deployed["config_sha256"] != lock["model_configs"][selection["winner"]]):
            raise ValueError("Activate the validation winner before running the holdout")
    if args.mode == "regression" and not (FINAL / "ablation_holdout.json").exists():
        raise ValueError("Preserve the first holdout result before replay")
    network = proof(args.require_isolation)
    if args.mode == "probe":
        scenarios = read(PROBE)["scenarios"]
        historical = {(r["text_vi"], r["intent"]): r["sample_id"]
                      for r in jsonl(WORK / "processed/test.jsonl") if not r.get("parent_id")}
        for scenario in scenarios:
            turn = scenario["turns"][-1]
            if (turn["message"], turn["intent"]) not in historical:
                raise ValueError(f"Probe {scenario['id']} is not a historical test case")
    else:
        scenarios = read(FINAL / GOLD["holdout" if args.mode == "regression" else args.mode])["scenarios"]
    llm_calls = []

    def reject_llm(*args, **kwargs):
        llm_calls.append("unexpected LLM call")
        raise AssertionError(llm_calls[-1])

    with (patch.object(NullLLM, "chat_json", reject_llm), patch.object(NullLLM, "chat_text", reject_llm),
          patch.object(OpenAICompatibleLLM, "chat_json_with_usage", reject_llm),
          patch.object(OpenAICompatibleLLM, "chat_text", reject_llm)):
        results = {"rule_only": full(None, scenarios)}
        kinds = (selection["winner"],) if args.mode in {"regression", "probe"} else KINDS
        for kind in kinds:
            nlu = LocalNLU(MODEL_DIR, kind)
            if args.mode not in {"regression", "probe"}:
                results[f"{kind}_only"] = only(nlu, scenarios)
            results[f"{kind}_hybrid"] = full(nlu, scenarios)
    report = {"evaluated_at_utc": now(), "lock_sha256": sha(LOCK), "network": network, "llm_calls": llm_calls,
              "set": args.mode, "results": results, "contrasts": compare(results),
              "routing_sha256": {name: sha(ROOT / "backend/app" / name) for name in
                                 ("chat_dialogue.py", "chat_language.py", "chat_nlu.py", "agents/safety_agent.py")},
              "deployment_sha256": sha(MODEL_DIR / "deployment.json"),
              "platform": platform.platform()}
    if args.mode != "validation":
        report["selection_sha256"] = sha(SELECTION)
    if args.mode == "regression":
        report["first_holdout_sha256"] = sha(FINAL / "ablation_holdout.json")
    if args.mode == "probe":
        report["probe_sha256"] = sha(PROBE)
        report["historical_samples"] = {s["id"]: historical[(s["turns"][-1]["message"], s["turns"][-1]["intent"])]
                                        for s in scenarios}
    write(output, report)
    if llm_calls or network["nonlocal_socket_attempts"]:
        raise RuntimeError("Offline verification failed")
    if args.mode == "validation":
        winner, ranks = choose(results)
        write(output_selection, {"winner": winner, "eligible_validation_ranks": ranks, "selected_at_utc": now(),
                                 "lock_sha256": sha(LOCK), "validation_sha256": sha(output), "protocol": PROTOCOL})
        print(f"Selected {winner} from dialogue validation")
    print(f"Wrote {output.name}")


if __name__ == "__main__":
    main()
