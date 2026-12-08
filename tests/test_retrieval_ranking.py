from app.rag.ranking import KnowledgeRanking, RetrievalError, fuse

import pytest


def test_rrf_ties_and_empty_branches(svc):
    a, b, c = svc.retriever.chunks[:3]
    hits = fuse({"bm25": [(a, 5), (b, 4), (c, 3)], "vector": [(b, .9), (a, .8)], "kg": []}, 2)
    assert [hit.chunk.chunk_id for hit in hits] == sorted([a.chunk_id, b.chunk_id])
    assert hits[0].score == pytest.approx(1 / 61 + 1 / 62)
    assert fuse({"bm25": []}, 2) == []


def test_ranking_bm25_parity_kg_trace_and_empty_path(svc):
    ranking = svc.coordinator.agents["knowledge"].ranking
    ranking._vector = svc.retriever
    query = "F_COM_GAO_LUT"
    assert [hit.chunk for hit in ranking.search(query, "bm25").hits] == [
        chunk for chunk, _ in svc.retriever.search(query, k=5)
    ]
    trace = ranking.search(query, "kg_hybrid").paths[0]
    assert trace["nodes"][0] == "F_COM_GAO_LUT" and len(trace["edges"]) == 4
    assert all(svc.retriever.get(chunk_id).doc_id == edge["source"]
               for edge in trace["edges"] for chunk_id in edge["chunk_ids"])
    query = "Động vật biết bay"
    assert ranking.search(query, "kg_hybrid").hits == ranking.search(query, "hybrid").hits


def test_vector_unavailable_separates_strict_and_runtime(svc):
    def missing(_):
        raise OSError("test fixture")

    ranking = KnowledgeRanking(svc.retriever, svc.catalog, svc.kg.food_paths, vector_factory=missing)
    with pytest.raises(RetrievalError, match="vector_unavailable"):
        ranking.search("chất xơ", "vector")
    fallback = ranking.search("chất xơ", "hybrid", allow_fallback=True)
    assert fallback.mode == "bm25" and fallback.fallback == "vector_unavailable"
