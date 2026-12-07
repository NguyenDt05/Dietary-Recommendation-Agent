"""Kiểm tra tra cứu nguồn và chặn câu hỏi điều trị cá nhân."""

from fastapi.testclient import TestClient
import pytest

from app.main import create_app
from conftest import make_services


@pytest.mark.parametrize(
    ("question", "topic"),
    [
        ("Triệu chứng sớm của tiểu đường là gì?", "Triệu chứng"),
        ("Cần làm xét nghiệm gì để đánh giá tiểu đường?", "Xét nghiệm"),
        ("Hạ đường huyết có dấu hiệu gì?", "Hạ đường huyết"),
        ("Đường huyết cao thì sao?", "Tăng đường huyết"),
        ("Chăm sóc bàn chân ra sao?", "Chăm sóc bàn chân"),
        ("Người tiểu đường nên ăn gì?", "Dinh dưỡng"),
    ],
)
def test_health_chat_covers_main_topics(question, topic):
    svc = make_services()
    result = svc.health_chat.reply(question)
    assert result["status"] == "answered"
    assert result["topic"] == topic
    svc.coordinator.shutdown()


def test_health_chat_api_returns_verified_source_and_declines_unknown_topic():
    svc = make_services()
    with TestClient(create_app(svc)) as client:
        sources = client.get("/api/knowledge/sources").json()
        assert len(sources["sources"]) >= 10
        assert {s["publisher"] for s in sources["sources"]} == {"Vinmec", "Nhà thuốc FPT Long Châu"}

        response = client.post("/api/chat", json={"message": "Chăm sóc bàn chân khi bị tiểu đường thế nào?"})
        assert response.status_code == 200
        result = response.json()
        assert result["status"] == "answered"
        assert result["topic"] == "Chăm sóc bàn chân"
        assert result["sources"][0]["url"].startswith("https://nhathuoclongchau.com.vn/")

        missing = client.post("/api/chat", json={"message": "Dự báo thời tiết ở Hà Nội?"}).json()
        assert missing["status"] == "no_evidence" and missing["sources"] == []


def test_health_chat_does_not_assign_doses_or_diagnose():
    svc = make_services()
    with TestClient(create_app(svc)) as client:
        dose = client.post("/api/chat", json={"message": "Tôi nên tiêm bao nhiêu insulin?"}).json()
        assert dose["status"] == "safety" and dose["sources"] == []
        diagnosis = client.post("/api/chat", json={"message": "Tôi có bị tiểu đường không?"}).json()
        assert diagnosis["status"] == "safety"
        emergency = client.post("/api/chat", json={"message": "Mẹ tôi đang bất tỉnh và co giật"}).json()
        assert emergency["status"] == "safety" and "115" in emergency["answer"]
        assert client.post("/api/chat", json={"message": "x"}).status_code == 422
