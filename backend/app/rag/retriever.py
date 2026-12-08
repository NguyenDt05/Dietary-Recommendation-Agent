"""Truy xuất bằng chứng (RAG) bằng BM25 trên kho ghi chú y khoa.

BM25 được tự cài để không phụ thuộc thư viện ngoài và hoạt động tốt với tiếng Việt
(tách theo âm tiết, thêm cặp âm tiết liền nhau để bắt từ ghép như "chất xơ").
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from ..catalog import normalize, strip_accents

_STOPWORDS = {
    "và", "là", "của", "có", "được", "cho", "các", "những", "một", "khi", "với", "trong", "thì", "này",
    "để", "từ", "hơn", "nên", "như", "không", "hoặc", "theo", "đã", "sẽ", "ở", "ra", "vào", "rằng",
}


def tokenize(text: str) -> list[str]:
    words = [w for w in re.findall(r"\w+", normalize(text)) if w not in _STOPWORDS and not w.isdigit()]
    words = [strip_accents(w) for w in words]
    bigrams = [f"{a}_{b}" for a, b in zip(words, words[1:])]
    return words + bigrams


@dataclass
class Chunk:
    chunk_id: str
    doc_id: str
    title: str
    section: str
    source: str
    doc_type: str
    text: str
    file_name: str = ""
    position: int = 0


def _parse_note(path: Path) -> tuple[dict, list[tuple[str, str]]]:
    raw = path.read_text(encoding="utf-8")
    meta: dict = {}
    body = raw
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)$", raw, flags=re.S)
    if m:
        for line in m.group(1).splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                meta[k.strip()] = v.strip()
        body = m.group(2)
    sections: list[tuple[str, str]] = []
    current_title, buf = "", []
    for line in body.splitlines():
        if line.startswith("## "):
            if buf and "".join(buf).strip():
                sections.append((current_title, "\n".join(buf).strip()))
            current_title, buf = line[3:].strip(), []
        else:
            buf.append(line)
    if buf and "".join(buf).strip():
        sections.append((current_title, "\n".join(buf).strip()))
    return meta, sections


class Retriever:
    def __init__(self, corpus_dir: Path, k1: float = 1.5, b: float = 0.75):
        self.k1, self.b = k1, b
        self.chunks: list[Chunk] = []
        for path in sorted(corpus_dir.glob("*.md")) + sorted(corpus_dir.glob("*.txt")):
            if path.name.lower() == "readme.md":
                continue
            meta, sections = _parse_note(path)
            doc_id = meta.get("id", path.stem)
            for i, (section, text) in enumerate(sections, start=1):
                self.chunks.append(
                    Chunk(
                        chunk_id=f"{doc_id}#{i}",
                        doc_id=doc_id,
                        title=meta.get("title", path.stem),
                        section=section,
                        source=meta.get("source", ""),
                        doc_type=meta.get("type", ""),
                        text=text,
                        file_name=path.name,
                        position=i,
                    )
                )
        self.by_id = {c.chunk_id: c for c in self.chunks}
        self._docs_tokens = [tokenize(f"{c.title} {c.section} {c.text}") for c in self.chunks]
        self._tf = [Counter(t) for t in self._docs_tokens]
        self._len = [len(t) for t in self._docs_tokens]
        self._avgdl = (sum(self._len) / len(self._len)) if self._len else 1.0
        df: Counter = Counter()
        for toks in self._docs_tokens:
            df.update(set(toks))
        n = len(self.chunks)
        self._idf = {term: math.log(1 + (n - d + 0.5) / (d + 0.5)) for term, d in df.items()}

    def _score(self, q_terms: list[str], idx: int) -> float:
        tf, dl = self._tf[idx], self._len[idx]
        score = 0.0
        for term in q_terms:
            f = tf.get(term, 0)
            if not f:
                continue
            idf = self._idf.get(term, 0.0)
            score += idf * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * dl / self._avgdl))
        return score

    def search(
        self, query: str, k: int = 3, doc_ids: set[str] | None = None, min_score: float = 1.5
    ) -> list[tuple[Chunk, float]]:
        q_terms = tokenize(query)
        scored = []
        for i, chunk in enumerate(self.chunks):
            if doc_ids is not None and chunk.doc_id not in doc_ids:
                continue
            s = self._score(q_terms, i)
            if s >= min_score:
                scored.append((chunk, s))
        scored.sort(key=lambda t: -t[1])
        return scored[:k]

    def get(self, chunk_id: str) -> Chunk | None:
        return self.by_id.get(chunk_id)

    def stats(self) -> dict:
        return {"documents": len({c.doc_id for c in self.chunks}), "chunks": len(self.chunks)}

    def manifest(self) -> dict:
        rows = [
            {"index": index, "chunk_id": chunk.chunk_id, "doc_id": chunk.doc_id,
             "title": chunk.title, "section": chunk.section, "source": chunk.source,
             "type": chunk.doc_type, "file": chunk.file_name, "position": chunk.position,
             "sha256": hashlib.sha256(chunk.text.encode("utf-8")).hexdigest()}
            for index, chunk in enumerate(self.chunks)
        ]
        version = hashlib.sha256(json.dumps(rows, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
        return {"corpus_sha256": version, "chunks": rows}
