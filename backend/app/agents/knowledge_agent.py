"""Knowledge Agent: giải thích bằng đồ thị tri thức và truy xuất bằng chứng (RAG)."""

from __future__ import annotations

import re

from ..kg.graph import KnowledgeGraph
from ..kg.neo4j_graph import Neo4jKnowledgeGraph
from ..rag.ranking import KnowledgeRanking
from ..rag.retriever import Chunk, Retriever
from ..schemas import Candidate, Evidence, Explanation
from .base import Agent

ROLE_ORDER = {"carb": 0, "protein": 1, "veg": 2, "fruit": 3, "snack": 4}

TOPIC_QUERIES = {
    "food_order": ("ăn rau và món đạm trước tinh bột sau thứ tự ăn giảm đường huyết sau ăn", {"note_food_order"}),
    "activity": ("đi bộ nhẹ sau bữa ăn giảm đường huyết sau ăn", {"note_post_meal_walking"}),
    "activity_safety": ("lưu ý an toàn vận động insulin sulfonylurea hạ đường huyết", {"note_post_meal_walking"}),
    "hypo": ("hạ đường huyết quy tắc 15-15 xử trí carbohydrate hấp thu nhanh", {"note_hypoglycemia"}),
    "hypo_urgent": ("khi nào cần trợ giúp y tế ngay dưới 54", {"note_hypoglycemia"}),
    "hyper": ("đường huyết trên 240 kiểm tra ceton", {"note_hyperglycemia_ketones"}),
    "nausea": ("buồn nôn nôn đau bụng dấu hiệu cần liên hệ cơ sở y tế", {"note_hyperglycemia_ketones"}),
    "targets": ("mục tiêu đường huyết sau ăn dưới 180", {"note_glycemic_targets"}),
    "portion": ("giảm khẩu phần tinh bột tải đường huyết GL", {"note_gi_gl"}),
}


def to_evidence(chunk: Chunk, score: float) -> Evidence:
    text = re.sub(r"\s+", " ", chunk.text).strip()
    quote = text if len(text) <= 240 else text[:237].rsplit(" ", 1)[0] + "…"
    return Evidence(
        chunk_id=chunk.chunk_id,
        doc_id=chunk.doc_id,
        title=chunk.title,
        section=chunk.section,
        source=chunk.source,
        quote_short=quote,
        score=round(score, 2),
    )


class KnowledgeAgent(Agent):
    name = "knowledge"

    def __init__(self, kg: KnowledgeGraph | Neo4jKnowledgeGraph, retriever: Retriever):
        super().__init__()
        self.kg = kg
        self.retriever = retriever
        self.ranking = KnowledgeRanking(retriever, kg.catalog, kg.food_paths)
        self.handlers = {"EXPLAIN": self.explain, "TOPIC_EVIDENCE": self.topic_evidence,
                         "SEARCH_HEALTH": self.search_health, "QUERY_GRAPH": self.query_graph,
                         "RETRIEVE_KNOWLEDGE": self.retrieve_knowledge}

    def retrieve_knowledge(self, payload: dict) -> dict:
        return {"retrieval": self.ranking.search(payload["query"], payload["mode"], k=payload["k"],
                                                 allow_fallback=payload.get("allow_fallback", False))}

    def search_health(self, payload: dict) -> dict:
        hits = self.retriever.search(payload["query"], k=2, min_score=2.0)
        return {"evidence": [to_evidence(chunk, score) for chunk, score in hits]}

    def query_graph(self, payload: dict) -> dict:
        food_id = payload["food_id"]
        return {"paths": self.kg.explain_food(food_id)[:2]}

    def _best_in_docs(self, query: str, doc_ids: set[str]) -> Evidence | None:
        hits = self.retriever.search(query, k=1, doc_ids=doc_ids, min_score=0.5)
        return to_evidence(*hits[0]) if hits else None

    def explain(self, payload: dict) -> dict:
        candidates: list[Candidate] = payload["candidates"]
        out: dict[str, Explanation] = {}
        for cand in candidates:
            paths, notes, evidence = [], [], []
            for item in sorted(cand.items, key=lambda it: ROLE_ORDER.get(it.role, 9)):
                for p in self.kg.explain_food(item.food_id):
                    if p.polarity == "good" or item.role in ("carb", "fruit"):
                        paths.append(p)
                    if p.polarity == "caution":
                        notes.append(
                            f"{item.name}: {' → '.join(p.nodes[1:])}. Vì vậy khẩu phần được giới hạn ở {item.grams:g} g."
                        )
            paths = paths[:5]
            seen_docs: set[str] = set()
            for p in paths:
                for doc in p.sources:
                    if doc in seen_docs:
                        continue
                    seen_docs.add(doc)
                    ev = self._best_in_docs(" ".join(p.nodes), {doc})
                    if ev and all(e.chunk_id != ev.chunk_id for e in evidence):
                        evidence.append(ev)
            out[cand.candidate_id] = Explanation(kg_paths=paths, evidence=evidence[:3], notes=notes[:2])
        return {"explanations": out}

    def topic_evidence(self, payload: dict) -> dict:
        result: dict[str, Evidence | None] = {}
        for topic in payload["topics"]:
            query, docs = TOPIC_QUERIES.get(topic, (topic, None))
            hits = self.retriever.search(query, k=1, doc_ids=docs, min_score=0.5)
            result[topic] = to_evidence(*hits[0]) if hits else None
        return {"evidence": result}
