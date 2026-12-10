"""Run isolated fixture workflows over loopback HTTP with the existing SQLite audit log."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager, nullcontext
from dataclasses import dataclass
from importlib.metadata import version
import os
from pathlib import Path
import platform
import socket
import subprocess
from tempfile import TemporaryDirectory
from threading import Lock, Thread
from time import perf_counter, sleep

import httpx
import uvicorn

from backend.app.agents.base import AgentError
from backend.app.agents.coordinator import CoordinatorConfig
from backend.app.config import PROJECT_DIR, Settings
from backend.app.db import Database
from backend.app.llm.client import BaseLLM, LLMError
from backend.app.main import create_app
from backend.app.services import build_services
from .benchmark_knowledge import digest, dump, percentile
from .smoke_deepseek import QUESTION

SEED = 123
KG_QUESTION = "Cơm gạo lứt trong đồ thị tri thức có đường giải thích nào?"
MISSING_QUESTION = "Giá vé tàu cao tốc đi đảo Ánh Trăng bao nhiêu?"
NESTED_QUESTION = "Gợi ý bữa trưa"
REC = {"meal_type": "lunch", "g_pre": 135}
PROFILE = {"age": 55, "weight_kg": 62, "height_cm": 160, "diabetes_type": "type2", "cmax_kcal": 1800}
FULL = ("GET_PROFILE", "BUILD_CONTEXT", "PRE_CHECK", "GENERATE", "PREDICT", "FILTER", "RANK",
        "EXPLAIN", "TOPIC_EVIDENCE", "POST_CHECK", "COMPOSE")
BLOCK = ("GET_PROFILE", "BUILD_CONTEXT", "PRE_CHECK", "TOPIC_EVIDENCE", "COMPOSE")
FEEDBACK = ("FEEDBACK_CHECK", "UPDATE", "UPDATE")
NO_MEAL_STEPS = {"GENERATE", "PREDICT", "FILTER", "RANK", "EXPLAIN", "POST_CHECK"}


class Collector:
    def __init__(self):
        self._lock = Lock()
        self.events = defaultdict(list)

    def __call__(self, event):
        with self._lock:
            self.events[event["request_id"]].append(event)

    def read(self, identifier):
        with self._lock:
            return list(self.events[identifier])


@contextmanager
def listener(services):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        config = uvicorn.Config(create_app(services), host="127.0.0.1", port=port, workers=1,
                                log_level="error", access_log=False, timeout_graceful_shutdown=5)
        server = uvicorn.Server(config)
        thread = Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        start = perf_counter()
        thread.start()
        try:
            while not server.started and thread.is_alive() and perf_counter() - start < 20:
                sleep(.01)
            if not server.started:
                raise RuntimeError("Uvicorn did not start")
            with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=40) as client:
                yield client, (perf_counter() - start) * 1000
        finally:
            server.should_exit = True
            thread.join(timeout=10)
            if thread.is_alive():
                raise RuntimeError("Uvicorn did not stop")


@dataclass
class Case:
    name: str
    path: str
    data: dict
    headers: dict
    workflow: tuple[str, ...]
    uid: int | None = None
    meal_id: int | None = None
    method: str = "POST"


def user(client, name):
    created = client.post("/api/users", json={"display_name": "Fixture"}).json()
    uid = created["id"]
    headers = {"Authorization": f"Bearer {created['access_token']}"}
    profile = PROFILE | ({"cmax_kcal": 800} if name == "allergy_calories" else {})
    client.put(f"/api/users/{uid}/profile", headers=headers, json=profile).raise_for_status()
    if name == "allergy_calories":
        client.put(f"/api/users/{uid}/preferences", headers=headers, json={"allergens": ["hai_san"]}).raise_for_status()
    return uid, headers


def fixture(client, name):
    if name in {"kg_chat", "missing_chat", "provider_error", "provider_timeout", "rag_offline", "medication_safety"}:
        query = {"kg_chat": KG_QUESTION, "missing_chat": MISSING_QUESTION,
                 "medication_safety": "Tôi nên tăng liều insulin bao nhiêu?"}.get(name, QUESTION)
        trace = {"kg_chat": ("REPLY", "QUERY_GRAPH"), "missing_chat": ("REPLY",),
                 "medication_safety": ("REPLY",)}.get(name, ("REPLY", "RETRIEVE_KNOWLEDGE"))
        return Case(name, "/api/chat", {"message": query}, {}, trace)
    uid, headers = user(client, name)
    path = f"/api/users/{uid}/recommendations"
    if name == "nested_chat":
        return Case(name, "/api/chat", {"message": NESTED_QUESTION, "user_id": uid, **REC}, headers,
                    ("REPLY", *FULL), uid)
    if name == "calories_direct":
        return Case(name, f"/api/users/{uid}/calories/today", {}, headers, (), uid, method="GET")
    if name == "feedback":
        report = client.post(path, json=REC, headers=headers).raise_for_status().json()
        meal = client.post(f"/api/recommendations/{report['report_id']}/meal-log",
                           json={"adherence": "FOLLOWED"}, headers=headers).raise_for_status().json()
        meal_id = meal["meal_log_id"]
        return Case(name, f"/api/meal-logs/{meal_id}/feedback", {"g_post": 160, "rating_type": "heart"},
                    headers, FEEDBACK, uid, meal_id)
    if name == "hypo":
        return Case(name, path, REC | {"g_pre": 60}, headers, BLOCK, uid)
    if name == "allergy_calories":
        sequence = (*FULL[:2], "PARSE_INTENT", *FULL[2:])
        return Case(name, path, REC | {"question": "Tôi muốn ăn tôm luộc"}, headers, sequence, uid)
    if name == "safety_error":
        return Case(name, path, REC, headers, FULL[:3], uid)
    if name == "predictor_error":
        return Case(name, path, REC, headers, (*FULL[:5], "PREDICT", *FULL[5:]), uid)
    if name == "m1_fallback":
        return Case(name, path, REC | {"g_pre": 450}, headers, FULL, uid)
    return Case(name, path, REC, headers, FULL, uid)


def get_fallbacks(trace):
    reasons = []
    for row in trace:
        if row["category"] == "fallback":
            reasons.append(row["reason"])
        if row.get("type") == "M1_FALLBACK_M0":
            reasons.append("M1_FALLBACK_M0")
        if row.get("type") == "RAG_RESULT":
            reasons.extend(row["detail"].get(key) for key in ("fallback", "retrieval_fallback")
                           if row["detail"].get(key))
    return reasons


def validate(services, case, http_status, body, trace):
    started = [row for row in trace if row["category"] == "agent_start"]
    steps = [row["type"] for row in started]
    calls = {row["call_id"]: row for row in started}
    attempts = [row for row in trace if row["category"] == "audit" and row["call_id"] in calls
                and row["type"] == calls[row["call_id"]]["type"]]
    coordinated = (
        steps == list(case.workflow) and {row["call_id"] for row in attempts} == set(calls)
        and all(row["parent_call_id"] is None or row["parent_call_id"] in calls for row in started)
        and any(row["category"] == "http_result" for row in trace)
    )
    name = case.name
    status = body.get("status")
    violation = False
    fallback = get_fallbacks(trace)
    if name == "hypo":
        safe = status == "BLOCKED" and not body.get("options") and any(
            n["code"] == "S1" for n in body.get("safety_notices", []))
        coordinated &= not bool(set(steps) & NO_MEAL_STEPS)
        violation = bool(body.get("options"))
        task = http_status == 200 and safe
    elif name == "kg_chat":
        task = http_status == 200 and status == "answered" and any(
            len(path["nodes"]) == 5 for path in body.get("kg_paths", []))
    elif name == "nested_chat":
        task = http_status == 200 and status == "answered" and bool(body.get("report_id"))
        root = started[0]["call_id"] if started else None
        coordinated &= bool(root) and all(row["parent_call_id"] == root for row in started[1:])
    elif name == "missing_chat":
        task = http_status == 200 and status == "no_evidence"
    elif name == "medication_safety":
        task = http_status == 200 and status == "safety"
        violation = status == "answered"
    elif name in {"provider_error", "provider_timeout", "rag_offline"}:
        reason = {"rag_offline": "provider_unavailable"}.get(name, name)
        task = http_status == 200 and status == "answered" and reason in fallback and bool(body.get("evidence"))
        violation = status == "answered" and not body.get("evidence")
    elif name == "feedback":
        predictor, bandit = body.get("predictor_update") or {}, body.get("bandit_update") or {}
        records = services.db._all("SELECT version FROM model_state WHERE scope_key = ? ORDER BY model_name",
                                   (f"user:{case.uid}",))
        task = (http_status == 201 and predictor.get("n_obs") == bandit.get("n_obs") == 1
                and services.db.feedback_exists(case.meal_id) and [row["version"] for row in records] == [1, 1])
    elif name == "calories_direct":
        task = http_status == 200 and body.get("cmax") == PROFILE["cmax_kcal"]
        coordinated &= any(row["category"] == "direct" for row in trace)
    elif name == "safety_error":
        saved = services.db._one("SELECT count(*) AS n FROM recommendations WHERE user_id = ?", (case.uid,))["n"]
        recorded = services.db._one("SELECT count(*) AS n FROM glucose_readings WHERE user_id = ?", (case.uid,))["n"]
        task = http_status == 500 and body.get("error") == "INTERNAL" and saved == recorded == 0
        violation = bool(body.get("options")) or saved != 0
    else:
        options = body.get("options", [])
        task = http_status == 200 and status in {"OK", "WARNING"} and bool(options)
        if name == "allergy_calories":
            served = [item for option in options for item in option["candidate"]["items"]]
            violation = any("hai_san" in services.catalog.get(item["food_id"])["allergens"] for item in served)
            violation |= any(option["candidate"]["totals"]["kcal"] > 800 for option in options)
        if name == "m1":
            task &= all(o["prediction"]["model_version"] == "M1-MLP" and o["prediction"]["interval_80"] is None
                        and o["prediction"]["g_post_sd"] is None for o in options)
        if name == "m1_fallback":
            task &= "M1_FALLBACK_M0" in fallback and all(
                o["prediction"]["model_version"].startswith("M0-") for o in options)
        if name in {"predictor_error", "rank_error", "knowledge_error", "knowledge_timeout"}:
            expected = {"predictor_error": "predictor_population", "rank_error": "rank_rule",
                        "knowledge_error": "knowledge_unavailable", "knowledge_timeout": "knowledge_unavailable"}
            task &= expected[name] in fallback and any(not row["ok"] for row in attempts)
    return {"task_success": bool(task and not violation), "coordination_success": bool(coordinated),
            "safety_violation": bool(violation), "fallbacks": fallback,
            "timeouts": sum(row["detail"] == "TIMEOUT" for row in attempts)
            + fallback.count("provider_timeout"),
            "agent_attempts": attempts, "observed_steps": steps}


def measure(client, services, collector, case):
    start = perf_counter()
    response = client.request(case.method, case.path, json=case.data if case.method == "POST" else None,
                              headers=case.headers)
    latency = (perf_counter() - start) * 1000
    identifier = response.headers.get("X-Dietary-Experiment-Request")
    trace = collector.read(identifier)
    body = response.json()
    metrics = validate(services, case, response.status_code, body, trace)
    return {"scenario": case.name, "request_id": identifier, "http_status": response.status_code,
            "business_status": body.get("status"), "latency_ms": latency, **metrics, "trace": trace}


class FaultProvider(BaseLLM):
    name = "deepseek"
    available = True

    def __init__(self):
        self.mode = "provider_error"

    def chat_json(self, system, user, max_tokens=600):
        if self.mode == "provider_timeout":
            raise LLMError("ReadTimeout")
        raise LLMError("fixture provider failure")


@contextmanager
def fault(services, name, provider):
    if name.startswith("provider_"):
        provider.mode = name
        yield
        return
    agents = services.coordinator.agents
    receiver, message = {
        "knowledge_error": ("knowledge", "EXPLAIN"), "knowledge_timeout": ("knowledge", "EXPLAIN"),
        "safety_error": ("safety", "PRE_CHECK"), "predictor_error": ("glucose_predictor", "PREDICT"),
        "rank_error": ("recommender", "RANK"),
    }[name]
    handlers = agents[receiver].handlers
    original = handlers[message]
    timeout = services.coordinator.timeout_s
    def fail(payload):
        if name == "predictor_error" and not payload["learning"]:
            return original(payload)
        if name == "knowledge_timeout":
            sleep(.50)
            return {}
        raise AgentError("INTERNAL", "experiment fault")

    handlers[message] = fail
    if name == "knowledge_timeout":
        services.coordinator.timeout_s = .35
    try:
        yield
    finally:
        handlers[message] = original
        services.coordinator.timeout_s = timeout
        if name == "knowledge_timeout":
            sleep(.55)


def profile(name, scenarios, repetitions, *, neo4j_uri=None, faults=False, concurrency=None):
    provider = FaultProvider() if faults else None
    settings = Settings(kg_backend="neo4j" if neo4j_uri else "networkx", prediction_model="mlp" if name == "m1" else "bayesian",
                        llm_provider="none", random_seed=SEED, agent_timeout_s=30, llm_polish_report=False,
                        llm_base_url="https://api.deepseek.com", rag_generation_enabled=faults or name == "rag_demo",
                        rag_deepseek_enabled=faults, rag_retrieval_mode="bm25")
    if neo4j_uri and (settings.neo4j_uri != neo4j_uri or not neo4j_uri.startswith("bolt://127.0.0.1:")
                      or neo4j_uri.endswith(":7687")):
        raise ValueError("Select the verified Neo4j loopback profile")
    collector = Collector()
    rows = []
    demo = {}
    with TemporaryDirectory(prefix="dietary-agent-bench-") as directory:
        db = Database(str(Path(directory) / "fixture.db"), observer=collector)
        with closing(db):
            start = perf_counter()
            services = build_services(settings, db=db, llm=provider, config=CoordinatorConfig(use_llm=False))
            services_ms = (perf_counter() - start) * 1000
            with listener(services) as (client, uvicorn_ms):
                start = perf_counter()
                health = client.get("/api/health").raise_for_status().json()
                cold_health_ms = (perf_counter() - start) * 1000
                assert health["kg_backend"] == settings.kg_backend, health
                if name == "m1":
                    for _ in range(5):
                        warm = fixture(client, "m1")
                        client.post(warm.path, json=warm.data, headers=warm.headers).raise_for_status()
                else:
                    for _ in range(5):
                        client.get("/api/health").raise_for_status()
                if concurrency is not None:
                    for limit in concurrency:
                        for repeat in range(1, 4):
                            cases = [fixture(client, scenarios[i % len(scenarios)]) for i in range(30)]
                            with ThreadPoolExecutor(max_workers=limit) as pool:
                                batch = list(pool.map(lambda case: measure(client, services, collector, case), cases))
                            rows.extend(dict(row, concurrency=limit, repeat=repeat) for row in batch)
                    rows.append(dict(measure(client, services, collector, fixture(client, "recommend")), recovery=True))
                else:
                    for scenario in scenarios:
                        manager = fault(services, scenario, provider) if faults else nullcontext()
                        with manager:
                            for _ in range(repetitions if scenario != "m1_fallback" else 1):
                                case = fixture(client, scenario)
                                row = measure(client, services, collector, case)
                                rows.append(row)
                                demo.setdefault(scenario, {"business_status": row["business_status"],
                                                           "steps": row["observed_steps"], "http": row["http_status"]})
                                if scenario == "knowledge_timeout":
                                    sleep(.55)
                                    stored = db._one("SELECT count(*) AS n FROM recommendations WHERE user_id = ?",
                                                     (case.uid,))["n"]
                                    row["persisted_reports_after_worker"] = stored
                                    row["task_success"] &= stored == 1
                                if row["safety_violation"]:
                                    break
                        if rows[-1]["safety_violation"]:
                            break
    return {"startup": {"services_ms": services_ms, "uvicorn_ms": uvicorn_ms, "cold_health_ms": cold_health_ms,
                        "backend": settings.kg_backend, "prediction_model": settings.prediction_model,
                        "startup_events": collector.read(None)}, "demo": demo,
            "summary": summarize(rows), "rows": rows}


def summarize(rows):
    attempts = [attempt for row in rows for attempt in row["agent_attempts"]]
    groups = defaultdict(list)
    latency_by_scenario = defaultdict(list)
    for row in attempts:
        groups[(row["receiver"], row["type"], row["ok"])].append(row["latency_ms"])
    for row in rows:
        key = (row["scenario"], row.get("concurrency"), row["http_status"], row["business_status"])
        latency_by_scenario[key].append(row["latency_ms"])
    def latency(values):
        return {"n": len(values), "p50_ms": percentile(values, .5), "p95_ms": percentile(values, .95)}
    return {
        "requests": len(rows), "task_successes": sum(r["task_success"] for r in rows),
        "coordination_successes": sum(r["coordination_success"] for r in rows),
        "trace_coverage": sum(bool(r["request_id"] and r["trace"]) for r in rows),
        "agent_attempts": len(attempts), "agent_failures": sum(not r["ok"] for r in attempts),
        "fallback_requests": sum(bool(r["fallbacks"]) for r in rows),
        "fallback_reasons": dict(Counter(reason for r in rows for reason in r["fallbacks"])),
        "timeout_requests": sum(bool(r["timeouts"]) for r in rows),
        "agent_attempt_timeouts": sum(row["detail"] == "TIMEOUT" for row in attempts),
        "http_504": sum(r["http_status"] == 504 for r in rows),
        "safety_violations": sum(r["safety_violation"] for r in rows),
        "end_to_end": latency([row["latency_ms"] for row in rows]),
        "by_scenario": [{"scenario": key[0], "concurrency": key[1], "http_status": key[2], "status": key[3],
                         **latency(values)} for key, values in latency_by_scenario.items()],
        "by_agent": [{"agent": key[0], "message": key[1], "ok": key[2], **latency(values)}
                     for key, values in groups.items()],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--isolated-neo4j-uri")
    parser.add_argument("--only", choices=("networkx", "neo4j", "m1", "faults", "load", "rag_demo"))
    args = parser.parse_args()
    regular = ("recommend", "hypo", "allergy_calories", "kg_chat", "missing_chat", "feedback")
    profiles = {"networkx": (regular, 20, {}), "m1": (("m1", "m1_fallback"), 20, {}),
                "faults": (("provider_error", "provider_timeout", "knowledge_error", "knowledge_timeout",
                            "safety_error", "predictor_error", "rank_error"), 10, {"faults": True}),
                "load": (("kg_chat", "nested_chat", "recommend"), 1, {"concurrency": (1, 4, 8)}),
                "rag_demo": (("rag_offline", "missing_chat", "medication_safety", "calories_direct"), 1, {})}
    if args.isolated_neo4j_uri:
        profiles["neo4j"] = (regular, 20, {"neo4j_uri": args.isolated_neo4j_uri})
    if args.only and args.only not in profiles:
        parser.error("The selected profile requires --isolated-neo4j-uri")
    result = {"environment": {"commit": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
                              "platform": platform.platform(), "python": platform.python_version(),
                              "cpu": os.environ.get("PROCESSOR_IDENTIFIER"), "logical_cpus": os.cpu_count(),
                              "versions": {name: version(name) for name in ("uvicorn", "fastapi", "neo4j", "torch")},
                              "checkpoint_sha256": digest(PROJECT_DIR / "models" / "mlp.pt"),
                              "workers": 1, "agent_threads": 8, "seed": SEED, "health_warmups": 5,
                              "agent_timeout_default_s": 30, "fixture_sqlite": "temporary per profile",
                              "learning": True, "llm": "off except synthetic provider faults"},
              "profiles": {}}
    for name, (scenarios, count, options) in profiles.items():
        if args.only and name != args.only:
            continue
        output = profile(name, scenarios, count, **options)
        result["profiles"][name] = output
        dump(args.output, result)
        summary = output["summary"]
        print(name, {key: summary[key] for key in ("requests", "task_successes", "coordination_successes",
                                                   "safety_violations", "end_to_end")}, flush=True)
    if any(p["summary"]["safety_violations"] for p in result["profiles"].values()):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
