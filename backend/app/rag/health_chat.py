"""Chat tra cứu giáo dục sức khỏe từ các tóm tắt có URL nguồn đã duyệt.

Không gửi câu hỏi hoặc hồ sơ người dùng tới dịch vụ ngoài. Mỗi câu trả lời được
lấy từ dữ liệu biên soạn; khi không khớp tài liệu, hệ thống từ chối suy đoán.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from ..catalog import normalize, strip_accents
from .retriever import tokenize


def plain(value: str) -> str:
    return strip_accents(normalize(value))


class HealthChat:
    def __init__(self, source_path: Path):
        data = json.loads(source_path.read_text(encoding="utf-8"))
        self.reviewed_at: str = data["reviewed_at"]
        self.items: list[dict] = data["items"]
        for item in self.items:
            if not item["url"].startswith("https://"):
                raise ValueError(f"Health source requires HTTPS: {item['id']}")

    def stats(self) -> dict:
        return {
            "entries": len(self.items),
            "source_urls": len({item["url"] for item in self.items}),
            "publishers": sorted({item["publisher"] for item in self.items}),
            "reviewed_at": self.reviewed_at,
        }

    @staticmethod
    def _source(item: dict) -> dict:
        return {key: item[key] for key in ("id", "title", "publisher", "url", "topic")}

    @staticmethod
    def _safety(query: str) -> str | None:
        q = plain(query)
        personal = bool(re.search(r"\b(toi|minh|me toi|bo toi|con toi|nguoi nha)\b", q))
        severe = any(term in q for term in ("bat tinh", "hon me", "co giat", "kho tho", "lo mo"))
        if personal and severe:
            return "Nếu người bệnh đang bất tỉnh, co giật, khó thở hoặc lơ mơ, hãy gọi cấp cứu 115 hoặc đến cơ sở y tế ngay. Không cho người không tỉnh táo ăn hoặc uống."
        if re.search(r"(lieu|bao nhieu|tang|giam|ngung|doi|tiem|uong)\b.{0,45}\b(insulin|thuoc|metformin)", q) or re.search(
            r"\b(insulin|thuoc|metformin)\b.{0,45}\b(lieu|bao nhieu|tang|giam|ngung|doi|tiem|uong)", q
        ):
            return "Mình không thể chỉ định liều, đổi hoặc ngừng thuốc/insulin. Hãy hỏi bác sĩ hoặc dược sĩ đang theo dõi bạn."
        if personal and re.search(r"\b(co bi|mac benh|chan doan|ket qua xet nghiem)\b", q):
            return "Mình không thể xác định bạn có mắc đái tháo đường qua chat. Hãy mang kết quả xét nghiệm tới bác sĩ để được đánh giá."
        return None

    def reply(self, message: str, history: list[dict] | None = None) -> dict:
        query = message.strip()
        if plain(query) in {"chao", "xin chao", "hello", "hi"}:
            return {
                "status": "greeting",
                "answer": "Chào bạn. Mình có thể tra cứu thông tin về đái tháo đường, triệu chứng, xét nghiệm, biến chứng, vận động và dinh dưỡng. Bạn muốn hỏi chủ đề nào?",
                "sources": [],
                "topic": None,
            }

        safety = self._safety(query)
        if safety:
            return {"status": "safety", "answer": safety, "sources": [], "topic": None}

        search_query = query
        q = plain(query)
        if history and (len(tokenize(query)) < 6 or any(x in q for x in ("con no", "ve no", "trieu chung do", "cai do"))):
            previous = next((t["content"] for t in reversed(history) if t["role"] == "user"), "")
            if previous:
                search_query = previous + " " + query

        query_tokens = set(tokenize(search_query))
        normalized_query = plain(search_query)
        ranked: list[tuple[float, dict]] = []
        for item in self.items:
            title_tokens = set(tokenize(item["topic"] + " " + item["title"]))
            summary_tokens = set(tokenize(item["summary"]))
            keyword_hits = sum(1 for keyword in item["keywords"] if plain(keyword) in normalized_query)
            overlap = len(query_tokens & title_tokens) + 0.25 * len(query_tokens & summary_tokens)
            score = 5 * keyword_hits + overlap
            if keyword_hits or overlap >= 2:
                ranked.append((score, item))
        ranked.sort(key=lambda pair: (-pair[0], pair[1]["id"]))

        if not ranked or ranked[0][0] < 2:
            return {
                "status": "no_evidence",
                "answer": "Mình chưa có nguồn đã kiểm tra để trả lời câu này. Bạn có thể hỏi về triệu chứng, xét nghiệm, biến chứng, chăm sóc bàn chân, vận động hoặc dinh dưỡng cho người đái tháo đường.",
                "sources": [],
                "topic": None,
            }

        top = ranked[0][1]
        sources = [self._source(top)]
        for _, item in ranked[1:]:
            if item["topic"] == top["topic"] and item["url"] != top["url"]:
                sources.append(self._source(item))
                break
        return {
            "status": "answered",
            "answer": top["summary"],
            "sources": sources,
            "topic": top["topic"],
        }
