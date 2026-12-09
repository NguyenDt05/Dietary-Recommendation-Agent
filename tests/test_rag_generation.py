import json

import pytest

from app.agents.knowledge_agent import to_evidence
from app.llm.client import BaseLLM, LLMError
from app.schemas import ChatRequest
from conftest import make_services

QUESTION = "Phương pháp đĩa ăn chia đĩa thế nào?"
KEY = "note_plate_method#1"


class CapturingDeepSeek(BaseLLM):
    name = "deepseek"
    available = True

    def __init__(self, fault=None):
        self.calls = []
        self.fault = fault

    def chat_json_with_usage(self, system, user, max_tokens):
        data = json.loads(user)
        self.calls.append((data, max_tokens))
        if self.fault == "error":
            raise LLMError("provider error")
        chunks = {row["chunk_id"]: row["text"] for row in data["context"]}
        quote = chunks[KEY]
        row = {"chunk_id": KEY, "claim": quote, "quote": quote}
        if self.fault == "forged":
            row["chunk_id"] = "invented#1"
        elif self.fault == "not_sent":
            row["chunk_id"] = "note_food_order#3"
        elif self.fault == "irrelevant":
            row["claim"] = row["quote"] = "Nên đi bộ khoảng 10 phút sau bữa ăn."
        elif self.fault == "unsupported":
            row["claim"] = quote.replace("một nửa", "toàn bộ")
        elif self.fault == "omitted_condition":
            row["claim"] = quote.replace("rau không tinh bột", "rau")
        elif self.fault == "abstain":
            return {"status": "no_evidence", "claims": []}, None
        return {"status": "answered", "claims": [row]}, {"total_tokens": 42}


@pytest.mark.parametrize("fault,reason", [
    (None, "generated"), ("forged", "extractive_fallback"), ("not_sent", "extractive_fallback"),
    ("irrelevant", "extractive_fallback"), ("unsupported", "extractive_fallback"),
    ("omitted_condition", "extractive_fallback"), ("error", "extractive_fallback"),
    ("abstain", "provider_abstention"),
])
def test_generation_validates_claim_content_and_citations(fault, reason):
    provider = CapturingDeepSeek(fault)
    svc = make_services(llm=provider, rag_generation_enabled=True, rag_deepseek_enabled=True,
                        llm_base_url="https://api.deepseek.com")
    try:
        answer = svc.coordinator.chat(ChatRequest(message=QUESTION))
        data, budget = provider.calls[0]
        assert set(data) == {"context", "question"} and data["question"] == QUESTION
        assert budget == 650 and len(provider.calls) == 1
        assert next(row for row in data["context"] if row["chunk_id"] == KEY)["text"] == svc.retriever.get(KEY).text
        if fault == "abstain":
            assert answer["status"] == "no_evidence"
        else:
            assert answer["evidence"][0]["chunk_id"] == KEY
            assert "một nửa" in answer["answer"] and "toàn bộ" not in answer["answer"]
        audit = svc.db._all("SELECT detail FROM audit_log WHERE type = 'RAG_RESULT'")
        assert json.loads(audit[0]["detail"])["reason"] == reason
    finally:
        svc.coordinator.shutdown()
        svc.db.close()


def test_sensitive_metadata_and_non_public_input_stay_local():
    provider = CapturingDeepSeek()
    svc = make_services(llm=provider, rag_generation_enabled=True, rag_deepseek_enabled=True,
                        llm_base_url="https://api.deepseek.com")
    try:
        for request in (
            ChatRequest(message=QUESTION, history=[{"role": "user", "content": "PRIVATE_MARKER"}]),
            ChatRequest(message=QUESTION, user_id=1, g_pre=120),
            ChatRequest(message=QUESTION + " PRIVATE_MARKER"),
            ChatRequest(message="Tôi nên tăng liều insulin bao nhiêu?"),
        ):
            svc.coordinator.chat(request)
        assert provider.calls == []

        rag = svc.coordinator.agents["chatbot"].rag
        retrieval = svc.coordinator.agents["knowledge"].ranking.search("F_COM_GAO_LUT", "bm25")
        result, meta = rag.run(rag.lookup(QUESTION), retrieval, to_evidence)
        assert result["status"] == "no_evidence" and not meta["provider_called"]
    finally:
        svc.coordinator.shutdown()
        svc.db.close()
