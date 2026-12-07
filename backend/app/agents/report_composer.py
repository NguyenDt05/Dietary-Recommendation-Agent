"""Report Composer: dựng lời văn cho báo cáo.

Văn bản gốc luôn được sinh từ mẫu câu (template) dựa trên dữ kiện có cấu trúc.
Nếu có LLM, LLM chỉ được viết lại cho tự nhiên hơn. Bản viết lại bị loại nếu xuất hiện
con số không có trong dữ kiện hoặc thiếu tên món.
"""

from __future__ import annotations

import math
import re

from ..config import MEAL_LABELS
from ..llm.client import BaseLLM, LLMError
from ..schemas import Report
from .base import Agent

STATUS_TEXT = {
    "IN_RANGE": "nằm trong ngưỡng mục tiêu",
    "NEAR_LIMIT": "sát ngưỡng trên của mục tiêu",
    "ABOVE_RANGE": "có thể vượt ngưỡng mục tiêu",
    "BELOW_RANGE": "có thể thấp hơn ngưỡng mục tiêu",
}

_SYSTEM = """Bạn là trợ lý dinh dưỡng thân thiện cho người bệnh tiểu đường.
Viết lại đoạn văn được cung cấp bằng tiếng Việt cho tự nhiên, ấm áp và ngắn gọn (tối đa 6 câu).
Quy tắc bắt buộc:
- KHÔNG thêm, bỏ hay thay đổi bất kỳ con số nào; giữ nguyên đơn vị.
- Giữ nguyên tên tất cả các món ăn.
- KHÔNG thêm lời khuyên y khoa mới, không nói về thuốc hay liều insulin.
- Chỉ trả về đoạn văn đã viết lại, không giải thích gì thêm."""

_NUM = re.compile(r"\d+(?:[.,]\d+)?")


def _numbers(text: str) -> set[str]:
    """Tập các con số xuất hiện trong văn bản, chuẩn hoá (",": dấu thập phân; 150.0 → "150")."""
    return {f"{float(n.replace(',', '.')):g}" for n in _NUM.findall(text)}


def _r(x: float) -> str:
    """Làm tròn nửa lên (giống JavaScript toFixed) để lời văn khớp số trên giao diện."""
    return str(int(math.floor(x + 0.5)))


class ReportComposer(Agent):
    name = "report_composer"

    def __init__(self, llm: BaseLLM):
        super().__init__()
        self.llm = llm
        self.handlers = {"COMPOSE": self.compose}

    def template(self, report: Report) -> str:
        meal = MEAL_LABELS[report.meal_type]
        if report.status in ("BLOCKED", "NEED_CONFIRMATION"):
            return " ".join(n.message for n in report.safety_notices) or "Chưa thể đưa ra gợi ý lúc này."
        if report.status == "NO_CANDIDATES" or not report.options:
            reason = " ".join(report.notes) if report.notes else "Không tìm được mâm phù hợp với các ràng buộc hiện tại."
            return f"Chưa tìm được gợi ý cho {meal}. {reason}"
        opt = report.options[0]
        c, p = opt.candidate, opt.prediction
        dishes = " + ".join(f"{it.name} ({it.grams:g} g)" for it in c.items)
        interval = (f" (khoảng {_r(p.interval_80[0])}–{_r(p.interval_80[1])})"
                    if p.interval_80 is not None else " (chưa có khoảng dự báo được hiệu chỉnh)")
        parts = [
            f"Gợi ý {meal}: {dishes}, khoảng {_r(c.totals.kcal)} kcal.",
            (
                f"Đường huyết 2 giờ sau ăn dự kiến khoảng {_r(p.g_post_mean)} mg/dL "
                f"{interval}, {STATUS_TEXT[p.status]} "
                f"{p.target[0]}–{p.target[1]} mg/dL của bạn. Độ tin cậy của dự báo: {p.confidence}."
            ),
        ]
        good = [kp for kp in opt.explanation.kg_paths if kp.polarity == "good"][:2]
        if good:
            parts.append("Lý do chọn: " + "; ".join(" → ".join(kp.nodes) for kp in good) + ".")
        for adv in report.advice[:2]:
            parts.append(adv.text)
        if report.calories:
            parts.append(f"Sau bữa này bạn còn khoảng {_r(report.calories.remaining_after)} kcal trong ngày.")
        return " ".join(parts)

    def compose(self, payload: dict) -> dict:
        report: Report = payload["report"]
        polish: bool = payload.get("polish", True)
        text = self.template(report)
        if not (polish and self.llm.available and report.options):
            return {"narrative": text, "source": "template", "llm_error": None}
        try:
            rewritten = self.llm.chat_text(_SYSTEM, text, max_tokens=600)
        except LLMError as exc:
            return {"narrative": text, "source": "template", "llm_error": str(exc)}
        problems = []
        extra = _numbers(rewritten) - _numbers(text)
        if extra:
            problems.append(f"số lạ: {sorted(extra)}")
        missing = [it.name for it in report.options[0].candidate.items if it.name.lower() not in rewritten.lower()]
        if missing:
            problems.append(f"thiếu món: {missing}")
        if problems:
            return {"narrative": text, "source": "template", "llm_error": "Bản viết lại bị loại (" + "; ".join(problems) + ")"}
        return {"narrative": rewritten, "source": "llm", "llm_error": None}
