"""Kiểm thử API end-to-end bằng FastAPI TestClient."""

from fastapi.testclient import TestClient

from app.main import create_app

from conftest import make_services


def test_api_end_to_end():
    svc = make_services()
    with TestClient(create_app(svc)) as client:
        health = client.get("/api/health").json()
        assert health["status"] == "ok" and health["foods"] > 50 and health["llm"]["available"] is False

        user = client.post("/api/users", json={"display_name": "An"}).json()
        uid = user["id"]
        client.headers.update({"Authorization": f"Bearer {user['access_token']}"})
        r = client.post(f"/api/users/{uid}/recommendations", json={"meal_type": "lunch", "g_pre": 130})
        assert r.status_code == 409  # chưa có hồ sơ

        bad = client.put(f"/api/users/{uid}/profile", json={"age": 50, "weight_kg": 60, "height_cm": 160, "cmax_kcal": 1800, "target_low": 190, "target_high": 180})
        assert bad.status_code == 422

        p = client.put(f"/api/users/{uid}/profile", json={"age": 50, "weight_kg": 60, "height_cm": 160, "cmax_kcal": 1800})
        assert p.status_code == 200 and p.json()["bmi"] == 23.4
        pr = client.put(f"/api/users/{uid}/preferences", json={"allergens": ["hai_san"], "ratings": {"F_COM_GAO_LUT": 1}})
        assert pr.status_code == 200
        assert client.put(f"/api/users/{uid}/preferences", json={"liked_foods": ["F_KHONG_CO"]}).status_code == 422

        rep = client.post(
            f"/api/users/{uid}/recommendations",
            json={"meal_type": "lunch", "g_pre": 7.2, "g_pre_unit": "mmol/L", "question": "trưa nay ăn gì cho đỡ tăng đường?"},
        ).json()
        assert rep["status"] in ("OK", "WARNING") and rep["options"]
        assert rep["glucose"]["g_pre"] == 129.6
        assert client.get(f"/api/recommendations/{rep['report_id']}").status_code == 200
        assert client.get(f"/api/recommendations/{rep['report_id']}/audit").json()

        log = client.post(f"/api/recommendations/{rep['report_id']}/meal-log", json={"adherence": "FOLLOWED"})
        assert log.status_code == 201
        assert client.post(f"/api/recommendations/{rep['report_id']}/meal-log", json={"adherence": "FOLLOWED"}).status_code == 409
        mid = log.json()["meal_log_id"]
        assert client.get(f"/api/users/{uid}/pending-feedback").json()[0]["meal_log_id"] == mid

        fb = client.post(f"/api/meal-logs/{mid}/feedback", json={"g_post": 160, "rating_type": "heart"})
        assert fb.status_code == 201 and fb.json()["predictor_update"]["n_obs"] == 1
        assert client.get(f"/api/users/{uid}/pending-feedback").json() == []

        hist = client.get(f"/api/users/{uid}/history").json()
        assert hist[0]["g_post"] == 160
        cal = client.get(f"/api/users/{uid}/calories/today").json()
        assert cal["cmax"] == 1800
        export = client.get(f"/api/users/{uid}/export").json()
        assert export["profile"]["age"] == 50

        assert client.post(f"/api/users/{uid}/glucose", json={"value": 900}).status_code == 422
        assert client.delete(f"/api/users/{uid}").status_code == 204
        assert client.get(f"/api/users/{uid}").status_code == 401  # token was revoked with the user

        page = client.get("/")
        assert page.status_code == 200 and "Trợ lý sức khỏe đái tháo đường" in page.text
