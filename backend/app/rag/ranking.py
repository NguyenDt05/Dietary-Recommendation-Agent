"""Bốn phương pháp truy xuất dùng chung snapshot corpus."""
from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field
from threading import Lock
from typing import Callable

import numpy as np
from neo4j.exceptions import DriverError, Neo4jError

from ..catalog import FoodCatalog, normalize, strip_accents
from ..kg.graph import GraphPath
from .retriever import Chunk, Retriever

MODES = ("bm25", "vector", "hybrid", "kg_hybrid")
MODEL = "intfloat/multilingual-e5-small"
REVISION = "614241f622f53c4eeff9890bdc4f31cfecc418b3"
CANDIDATE_DEPTH = 10
RRF_CONSTANT = 60


class RetrievalError(RuntimeError):
    pass


class ExactVectorIndex:
    def __init__(self, chunks: list[Chunk], local_files_only: bool = True):
        from sentence_transformers import SentenceTransformer

        self.chunks = chunks
        self.model = SentenceTransformer(MODEL, revision=REVISION, device="cpu",
                                         local_files_only=local_files_only, trust_remote_code=False,
                                         model_kwargs={"use_safetensors": True})
        passages = [f"passage: {chunk.title}\n{chunk.section}\n{chunk.text}" for chunk in chunks]
        limit = self.model.max_seq_length
        self.truncated_chunks = [
            chunk.chunk_id for chunk, text in zip(chunks, passages)
            if len(self.model.tokenizer(text, truncation=False, verbose=False)["input_ids"]) > limit
        ]
        self.embeddings = np.ascontiguousarray(
            self.model.encode(passages, normalize_embeddings=True, show_progress_bar=False), dtype=np.float32
        )
        self._lock = Lock()
        try:
            import faiss
        except (ImportError, OSError):
            self.faiss_index = None
        else:
            self.faiss_index = faiss.IndexFlatIP(self.embeddings.shape[1])
            self.faiss_index.add(self.embeddings)

    def search(self, query: str, k: int) -> list[tuple[Chunk, float]]:
        with self._lock:
            query_vector = np.ascontiguousarray(
                self.model.encode([f"query: {query}"], normalize_embeddings=True, show_progress_bar=False),
                dtype=np.float32,
            )
        if self.faiss_index is None:
            scores = enumerate((self.embeddings @ query_vector[0]).tolist())
        else:
            values, indices = self.faiss_index.search(query_vector, len(self.chunks))
            scores = zip(indices[0].tolist(), values[0].tolist())
        ranked = sorted(scores, key=lambda item: (-round(item[1], 6), self.chunks[item[0]].chunk_id))
        return [(self.chunks[index], score) for index, score in ranked[:k]]


@dataclass
class RankedHit:
    chunk: Chunk
    score: float
    components: dict


@dataclass
class SearchResult:
    mode: str
    hits: list[RankedHit]
    paths: list[dict] = field(default_factory=list)
    fallback: str | None = None


def fuse(branches: dict[str, list[tuple[Chunk, float]]], k: int) -> list[RankedHit]:
    chunks: dict[str, Chunk] = {}
    components: dict[str, dict] = defaultdict(dict)
    for branch, hits in branches.items():
        for rank, (chunk, score) in enumerate(hits, start=1):
            chunks[chunk.chunk_id] = chunk
            components[chunk.chunk_id].setdefault(branch, {"rank": rank, "score": score})
    ranked = [
        RankedHit(chunk, sum(1 / (RRF_CONSTANT + item["rank"]) for item in components[key].values()),
                  components[key])
        for key, chunk in chunks.items()
    ]
    return sorted(ranked, key=lambda hit: (-hit.score, hit.chunk.chunk_id))[:k]


class KnowledgeRanking:
    def __init__(self, retriever: Retriever, catalog: FoodCatalog,
                 food_paths: Callable[[str], list[GraphPath]], vector_factory=ExactVectorIndex):
        self.retriever = retriever
        self.catalog = catalog
        self.food_paths = food_paths
        self.vector_factory = vector_factory
        self._vector = None
        self._lock = Lock()
        self._by_doc: dict[str, list[Chunk]] = defaultdict(list)
        for chunk in retriever.chunks:
            self._by_doc[chunk.doc_id].append(chunk)

    @property
    def vector(self) -> ExactVectorIndex:
        with self._lock:
            if self._vector is None:
                self._vector = self.vector_factory(self.retriever.chunks)
            return self._vector

    def _food_ids(self, query: str) -> list[str]:
        normalized = strip_accents(normalize(query))
        ids = {food_id for food_id in self.catalog.by_id
               if re.search(r"\b" + re.escape(food_id.lower()) + r"\b", normalized)}
        for _, alias, candidates in self.catalog.alias_index:
            if len(alias) > 3 and len(candidates) == 1:
                pattern = r"(?<!\w)" + re.escape(alias) + r"(?!\w)"
                if re.search(pattern, normalized):
                    ids.add(candidates[0])
                    normalized = re.sub(pattern, " ", normalized)
        return sorted(ids)

    def _graph(self, query: str) -> tuple[list[tuple[Chunk, float]], list[dict]]:
        chunks: dict[str, Chunk] = {}
        traces = []
        for food_id in self._food_ids(query):
            for path in self.food_paths(food_id):
                edges = []
                for start, end, relation, source in zip(path.node_ids, path.node_ids[1:], path.relations,
                                                        path.edge_sources):
                    mapped = self._by_doc.get(source, [])
                    for chunk in mapped:
                        chunks.setdefault(chunk.chunk_id, chunk)
                    edges.append({"from": start, "to": end, "relation": relation, "source": source,
                                  "chunk_ids": [chunk.chunk_id for chunk in mapped]})
                traces.append({"food_id": food_id, "nodes": path.node_ids, "edges": edges,
                               "polarity": path.polarity})
        return [(chunk, 1.0) for chunk in chunks.values()][:CANDIDATE_DEPTH], traces

    def search(self, query: str, mode: str, k: int = 5, *, allow_fallback: bool = False) -> SearchResult:
        if mode not in MODES or k < 1:
            raise ValueError("Invalid retrieval mode or top-k")
        if mode == "bm25":
            hits = self.retriever.search(query, k=k)
            return SearchResult(mode, [RankedHit(chunk, score, {"bm25": {"rank": rank, "score": score}})
                                       for rank, (chunk, score) in enumerate(hits, start=1)])
        try:
            vectors = self.vector.search(query, k if mode == "vector" else CANDIDATE_DEPTH)
        except (ImportError, OSError, RuntimeError, ValueError, AttributeError) as exc:
            if not allow_fallback:
                raise RetrievalError("vector_unavailable") from exc
            result = self.search(query, "bm25", k)
            result.fallback = "vector_unavailable"
            return result
        if mode == "vector":
            return SearchResult(mode, [RankedHit(chunk, score, {"vector": {"rank": rank, "score": score}})
                                       for rank, (chunk, score) in enumerate(vectors, start=1)])
        branches = {"bm25": self.retriever.search(query, k=CANDIDATE_DEPTH), "vector": vectors}
        paths = []
        if mode == "kg_hybrid":
            try:
                branches["kg"], paths = self._graph(query)
            except (DriverError, Neo4jError, OSError, TimeoutError) as exc:
                if not allow_fallback:
                    raise RetrievalError("kg_unavailable") from exc
                return SearchResult("hybrid", fuse(branches, k), fallback="kg_unavailable")
        return SearchResult(mode, fuse(branches, k), paths)
