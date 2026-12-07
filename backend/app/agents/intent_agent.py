"""Intent Agent: hiểu câu hỏi tự nhiên → ý định và ràng buộc có cấu trúc.

Chiến lược:
1. Luôn chạy bộ phát hiện câu hỏi y khoa bằng luật (thuốc, insulin, chẩn đoán). Không phụ thuộc LLM.
2. Nếu có LLM: yêu cầu trả JSON theo schema, sau đó đối chiếu tên món với danh mục.
3. Nếu LLM lỗi / không có: phân tích bằng luật (từ khoá bữa ăn, tên món, phủ định).
"""

from __future__ import annotations

import re

from pydantic import ValidationError

from ..catalog import FoodCatalog, normalize, strip_accents
from ..llm.client import BaseLLM, LLMError
from ..schemas import MealIntent
from .base import Agent

_MEAL_WORDS = [
    ("breakfast", ["bữa sáng", "ăn sáng", "buổi sáng", "sáng nay", "sáng mai", "sáng"]),
    ("lunch", ["bữa trưa", "ăn trưa", "buổi trưa", "trưa nay", "trưa mai", "trưa"]),
    ("dinner", ["bữa tối", "ăn tối", "buổi tối", "tối nay", "tối mai", "bữa chiều", "tối"]),
    ("snack", ["bữa phụ", "ăn phụ", "ăn vặt", "bữa xế", "ăn nhẹ"]),
]
_NEGATIONS = ["không muốn", "không ăn", "không thích", "đừng", "tránh", "kiêng", "bỏ", "không", "ko ", "khong"]
_MEDICAL_PATTERNS = {
    "insulin_dose": r"(liều|tiêm|bao nhiêu)\W+(\w+\W+){0,4}insulin|insulin\W+(\w+\W+){0,4}(liều|bao nhiêu|đơn vị|tiêm)",
    "medication": r"\b(thuốc|metformin|sulfonylurea|gliclazide|glimepiride|uống thuốc|ngưng thuốc|đổi thuốc)\b",
    "diagnosis": r"\b(chẩn đoán|có bị|mắc bệnh gì|bệnh gì)\b",
}

_SYSTEM_PROMPT = """Bạn là bộ phân tích yêu cầu cho ứng dụng gợi ý bữa ăn dành cho người tiểu đường.
Nhiệm vụ: đọc câu của người dùng và trả về DUY NHẤT một JSON object với các trường:
- "intent": "MEAL_RECOMMENDATION" nếu người dùng hỏi về bữa ăn/món ăn, ngược lại "OTHER".
- "meal_type": một trong "breakfast", "lunch", "dinner", "snack" hoặc null nếu không nói rõ.
- "must_include": danh sách tên món hoặc nguyên liệu người dùng MUỐN ăn (giữ nguyên cách viết tiếng Việt).
- "avoid": danh sách tên món hoặc nguyên liệu người dùng KHÔNG muốn ăn.
- "goal": mô tả ngắn mục tiêu, ví dụ "limit_glucose_spike".
- "confidence": số từ 0 đến 1.
Chỉ dùng tên món có trong danh sách tham khảo nếu có thể. Không đưa lời khuyên y khoa. Không thêm trường khác."""


class IntentAgent(Agent):
    name = "intent"

    def __init__(self, llm: BaseLLM, catalog: FoodCatalog):
        super().__init__()
        self.llm = llm
        self.catalog = catalog
        self.handlers = {"PARSE_INTENT": self.parse_intent}

    # ------------------------------------------------------------ public
    def parse_intent(self, payload: dict) -> dict:
        question: str = (payload.get("question") or "").strip()
        use_llm: bool = payload.get("use_llm", True)
        if not question:
            return {"intent": MealIntent(source="none")}
        flags = self.detect_medical(question)
        intent: MealIntent | None = None
        llm_error = None
        if use_llm and self.llm.available:
            try:
                intent = self._parse_with_llm(question)
            except (LLMError, ValidationError, ValueError) as exc:
                llm_error = str(exc)
        if intent is None:
            intent = self._parse_with_rules(question)
        intent.medical_flags = sorted(set(intent.medical_flags) | set(flags))
        return {"intent": intent, "llm_error": llm_error}

    # ------------------------------------------------------------ y khoa (luôn chạy)
    @staticmethod
    def detect_medical(question: str) -> list[str]:
        text = normalize(question)
        return [flag for flag, pat in _MEDICAL_PATTERNS.items() if re.search(pat, text)]

    # ------------------------------------------------------------ luật
    def _match_foods(self, text: str) -> list[tuple[int, str, list[str]]]:
        """Tìm bí danh món trong câu (ưu tiên bí danh dài). Trả (vị trí, bí danh, [food_id]).

        Chỉ so khớp kiểu không dấu khi cả câu được gõ không dấu, để tránh nhầm
        (ví dụ "cảm" thành "cam", "bỏ" thành "bò").
        """
        accentless = text == strip_accents(text)
        found: list[tuple[int, str, list[str]]] = []
        taken = [False] * len(text)
        for alias, alias_plain, ids in self.catalog.alias_index:
            needle = alias_plain if accentless else alias
            for m in re.finditer(rf"(?<!\w){re.escape(needle)}(?!\w)", text):
                s, e = m.span()
                if any(taken[s:e]):
                    continue
                for i in range(s, e):
                    taken[i] = True
                found.append((s, alias, ids))
        found.sort()
        return found

    def _parse_with_rules(self, question: str) -> MealIntent:
        text = normalize(question)
        meal_type = None
        for mt, words in _MEAL_WORDS:
            if any(re.search(rf"(?<!\w){re.escape(w)}(?!\w)", text) for w in words):
                meal_type = mt
                break
        must: list[list[str]] = []
        avoid: set[str] = set()
        mentions: list[str] = []
        for pos, alias, ids in self._match_foods(text):
            window = text[max(0, pos - 18) : pos]
            mentions.append(alias)
            if any(neg in window for neg in _NEGATIONS):
                avoid.update(ids)
            else:
                must.append(ids)
        must = [g for g in must if not set(g) <= avoid]
        return MealIntent(
            intent="MEAL_RECOMMENDATION",
            meal_type=meal_type,
            must_include=must[:3],
            avoid=sorted(avoid),
            confidence=0.7 if (must or avoid or meal_type) else 0.4,
            source="rules",
            mentions=mentions,
        )

    # ------------------------------------------------------------ LLM
    def _names_to_ids(self, names: list[str]) -> list[list[str]]:
        groups = []
        for name in names:
            matches = self._match_foods(normalize(str(name)))
            if matches:
                ids = sorted({i for _, _, g in matches for i in g})
                groups.append(ids)
        return groups

    def _parse_with_llm(self, question: str) -> MealIntent:
        reference = ", ".join(sorted({f["name"] for f in self.catalog.foods}))
        user = f"Danh sách món tham khảo: {reference}\n\nCâu của người dùng: \"{question}\"\n\nTrả về JSON."
        data = self.llm.chat_json(_SYSTEM_PROMPT, user, max_tokens=400)
        must_names = data.get("must_include") or []
        avoid_names = data.get("avoid") or []
        if not isinstance(must_names, list) or not isinstance(avoid_names, list):
            raise ValueError("must_include/avoid phải là danh sách")
        # Đối chiếu với chính câu chữ của người dùng: nếu người dùng nói chung ("bún") mà LLM
        # thu hẹp thành một món cụ thể ("bún gạo lứt"), dùng nhóm rộng theo đúng lời người dùng.
        rule_groups = [ids for _, _, ids in self._match_foods(normalize(question))]
        avoid_ids = sorted({i for g in self._names_to_ids(avoid_names) for i in g})
        must_groups = []
        for g in self._names_to_ids(must_names):
            wider = [rg for rg in rule_groups if set(g) <= set(rg)]
            g = max(wider, key=len) if wider else g
            if not set(g) <= set(avoid_ids) and g not in must_groups:
                must_groups.append(g)
        meal_type = data.get("meal_type")
        if meal_type not in ("breakfast", "lunch", "dinner", "snack"):
            meal_type = None
        intent_value = data.get("intent")
        return MealIntent(
            intent=intent_value if intent_value in ("MEAL_RECOMMENDATION", "OTHER") else "MEAL_RECOMMENDATION",
            meal_type=meal_type,
            must_include=must_groups[:3],
            avoid=avoid_ids,
            goal=str(data.get("goal") or "limit_glucose_spike")[:60],
            confidence=float(max(0.0, min(1.0, float(data.get("confidence", 0.8))))),
            source="llm",
            mentions=[str(n) for n in must_names + avoid_names][:10],
        )
