"""Ownership and external service failure checks at the API boundary."""

import httpx
from fastapi.testclient import TestClient
from neo4j.exceptions import ServiceUnavailable

from app.llm.client import LLMError, OpenAICompatibleLLM
from app.main import create_app
from conftest import make_services


def test_personal_data_requires_owner_token():
    svc = make_services()
    with TestClient(create_app(svc)) as client:
        first = client.post("/api/users", json={"display_name": "A"}).json()
        second = client.post("/api/users", json={"display_name": "B"}).json()
        first_headers = {"Authorization": f"Bearer {first['access_token']}"}
        second_headers = {"Authorization": f"Bearer {second['access_token']}"}
        uid = first["id"]
        assert client.get(f"/api/users/{uid}/export").status_code == 401
        assert client.get("/api/users").status_code == 401
        assert client.get(f"/api/users/{uid}/export", headers=second_headers).status_code == 403
        assert client.put(f"/api/users/{uid}/profile", json={"age": 55, "weight_kg": 62,
                          "height_cm": 160, "cmax_kcal": 1800}, headers=second_headers).status_code == 403
        assert client.post("/api/chat", json={"message": "predict glucose", "user_id": uid,
                           "meal_type": "lunch", "g_pre": 130}, headers=second_headers).status_code == 403
        assert client.post("/api/chat", json={"message": "predict glucose", "user_id": uid,
                           "meal_type": "lunch", "g_pre": 130}).status_code == 401
        assert client.put(f"/api/users/{uid}/profile", json={"age": 55, "weight_kg": 62,
                          "height_cm": 160, "cmax_kcal": 1800}, headers=first_headers).status_code == 200
        assert [u["id"] for u in client.get("/api/users", headers=first_headers).json()] == [uid]
        rec = client.post(f"/api/users/{uid}/recommendations", json={"meal_type": "lunch", "g_pre": 130},
                          headers=first_headers).json()["report_id"]
        for path in (f"/api/recommendations/{rec}", f"/api/recommendations/{rec}/audit"):
            assert client.get(path).status_code == 401
            assert client.get(path, headers=second_headers).status_code == 403
        assert client.post(f"/api/recommendations/{rec}/meal-log", json={"adherence": "FOLLOWED"},
                           headers=second_headers).status_code == 403
        meal_id = client.post(f"/api/recommendations/{rec}/meal-log", json={"adherence": "FOLLOWED"},
                              headers=first_headers).json()["meal_log_id"]
        assert client.post(f"/api/meal-logs/{meal_id}/feedback", json={"g_post": 150,
                           "rating_type": "heart"}, headers=second_headers).status_code == 403
        assert client.delete(f"/api/users/{uid}", headers=first_headers).status_code == 204
        assert client.get(f"/api/users/{uid}", headers=first_headers).status_code == 401


def test_existing_user_can_rotate_token_without_exposing_hash(svc):
    uid = svc.db.create_user("Existing")
    first = svc.db.issue_user_token(uid)
    second = svc.db.issue_user_token(uid)
    assert first != second
    assert svc.db.user_for_token(first) is None
    assert svc.db.user_for_token(second) == uid
    assert "token" not in svc.db.get_user(uid)


def test_neo4j_connectivity_failure_uses_networkx(monkeypatch):
    from app import services

    def unavailable(*args, **kwargs):
        raise ServiceUnavailable("offline")

    monkeypatch.setattr(services, "Neo4jKnowledgeGraph", unavailable)
    svc = make_services(kg_backend="neo4j", neo4j_password="test-only")
    try:
        assert svc.kg.explain_food("F_COM_GAO_LUT")
        assert any(row["type"] == "NEO4J_FALLBACK_NETWORKX" for row in svc.db.audit_for_task("startup"))
        with TestClient(create_app(svc)) as client:
            assert client.get("/api/health").json()["kg_backend"] == "networkx"
    finally:
        svc.coordinator.shutdown()


def test_deepseek_timeout_does_not_expose_api_key(monkeypatch):
    secret = "test-key-should-stay-private"
    llm = OpenAICompatibleLLM("deepseek", secret, "https://api.deepseek.com", "deepseek-chat", 0.1)

    def timeout(*args, **kwargs):
        assert kwargs["timeout"] == 0.1
        raise httpx.ReadTimeout(f"network failure {secret}")

    monkeypatch.setattr(httpx, "post", timeout)
    try:
        llm.chat_json("system", "user")
        assert False, "Expected a bounded LLM error"
    except LLMError as exc:
        assert secret not in str(exc)
        assert "ReadTimeout" in str(exc)
    assert secret not in str(llm.describe())
    configured = OpenAICompatibleLLM("deepseek", secret,
                                      f"https://user:{secret}@api.deepseek.com/v1?key={secret}",
                                      "deepseek-chat")
    assert configured.describe()["base_url"] == "https://api.deepseek.com/v1"
    assert secret not in str(configured.describe())
