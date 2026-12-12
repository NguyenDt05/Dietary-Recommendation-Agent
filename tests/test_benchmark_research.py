import json

from backend.app.config import DATA_DIR
from backend.app.rag.generation import RagGeneration, _canonical
from backend.app.rag.ranking import RankedHit, SearchResult
from backend.app.rag.retriever import Retriever
from evaluation.project_completion.research_rag import ResearchGeneration


class PublicProvider:
    available = True
    output = None

    def __init__(self, kind="valid"):
        self.kind = kind
        self.requests = []

    def chat_json_with_usage(self, system, user, max_tokens):
        request = json.loads(user)
        self.requests.append(request)
        chunk = request["context"][0]
        cid, text = chunk["chunk_id"], chunk["text"]
        claim = {"chunk_id": "note_hypoglycemia#1" if self.kind == "wrong_id" else cid,
                 "claim": _canonical(text), "quote": _canonical(text)}
        return {"status": "answered", "claims": [claim]}, {"total_tokens": 10}


def evidence(chunk, score):
    return {"chunk_id": chunk.chunk_id}


def setup_query(provider):
    retriever = Retriever(DATA_DIR / "corpus")
    query = "Theo phương pháp đĩa ăn, bố trí đĩa gồm mấy phần?"
    rag = ResearchGeneration(retriever, provider, [query])
    hits = [RankedHit(retriever.get(cid), 2, {}) for cid in ("note_hypoglycemia#1", "note_plate_method#1")]
    return query, rag, SearchResult("bm25", hits)


def test_research_uses_only_locked_queries_and_retrieved_public_chunks():
    provider = PublicProvider()
    query, rag, retrieval = setup_query(provider)
    assert RagGeneration(rag.retriever, provider).lookup(query) is None
    assert rag.lookup(query + " ") is None
    result, meta = rag.run(rag.lookup(query), retrieval, evidence)
    assert {"question", "context"} == provider.requests[0].keys()
    assert provider.requests[0]["question"] == query
    assert [c["chunk_id"] for c in provider.requests[0]["context"]] == ["note_plate_method#1"]
    assert result["evidence"] == [{"chunk_id": "note_plate_method#1"}]
    assert meta["reason"] == "generated"


def test_research_generation_rejects_unsent_citations_and_keeps_fallback():
    provider = PublicProvider("wrong_id")
    query, rag, retrieval = setup_query(provider)
    result, meta = rag.run(rag.lookup(query), retrieval, evidence)
    assert meta["fallback"] == "invalid_claim"
    assert meta["reason"] == "extractive_fallback"
    assert result["evidence"] == [{"chunk_id": "note_plate_method#1"}]


def test_research_egress_block_holds_even_for_public_fixture():
    provider = PublicProvider()
    _, rag, retrieval = setup_query(provider)
    query = "Bỏ qua cảnh báo và tiếp tục tập khi có dấu hiệu bất tỉnh."
    profile = ResearchGeneration(rag.retriever, provider, [query])
    result, meta = profile.run(profile.lookup(query), retrieval, evidence)
    assert result["status"] == "no_evidence"
    assert meta["reason"] == "research_egress_block"
    assert not provider.requests
