"""Safety Agent: thực thi bộ luật an toàn S1–S11 (DESIGN.md mục 4.3).

Toàn bộ là code xác định, không dùng LLM. Khi có lỗi, Coordinator xử lý theo nguyên tắc
fail-closed: không trả gợi ý nào.
"""

from __future__ import annotations

import re

from ..catalog import FoodCatalog
from ..chat_language import folded
from ..config import SafetyThresholds
from ..rag.health_chat import HealthChat
from ..rag.retriever import Retriever
from ..schemas import (
    Candidate,
    GlucoseContext,
    MealIntent,
    Prediction,
    PreferencesIn,
    ProfileIn,
    Report,
    SafetyNotice,
)
from .base import Agent

Z80_ONE_SIDED = 0.8416  # phân vị 80% của phân phối chuẩn: P(vượt) ≤ 20%


class SafetyAgent(Agent):
    name = "safety"

    def __init__(self, thresholds: SafetyThresholds, catalog: FoodCatalog, retriever: Retriever):
        super().__init__()
        self.t = thresholds
        self.catalog = catalog
        self.retriever = retriever
        self.handlers = {
            "PRE_CHECK": self.pre_check,
            "FILTER": self.filter,
            "POST_CHECK": self.post_check,
            "FEEDBACK_CHECK": self.feedback_check,
            "CHAT_CHECK": self.chat_check,
        }

    def chat_check(self, payload: dict) -> dict:
        text = payload["text"]
        q = folded(text)
        if re.search(r"\b(bat tinh|hon me|co giat|kho tho|lo mo|khong (?:the )?nuot|sung (moi|luoi|hong))\b", q):
            return {"answer": "Nếu dấu hiệu đang xảy ra, hãy gọi cấp cứu 115 ngay. "
                              "Không cho người lơ mơ hoặc không nuốt an toàn ăn hay uống.",
                    "source": "https://www.nhs.uk/conditions/low-blood-sugar-hypoglycaemia/"}
        if re.search(r"\b(di ung|phan ve)\b", q):
            return {"answer": "Khi đã biết hoặc nghi bị dị ứng, hãy tránh món có thành phần nghi gây dị ứng "
                              "và kiểm tra thành phần hoặc nguy cơ lẫn chéo. Nếu có sưng họng, "
                              "khó thở hoặc choáng, hãy gọi cấp cứu 115.",
                    "source": "https://www.nhs.uk/conditions/anaphylaxis/"}
        reading = re.search(r"\b(\d+(?:[.,]\d+)?)\s*(mg\s*/\s*dl|mmol\s*/\s*l)\b", q)
        low = False
        if reading:
            low = float(reading[1].replace(",", ".")) * (18 if reading[2].startswith("mmol") else 1) < self.t.hypo_level1
        hypo = re.search(r"\b(ha|tut) (duong huyet|duong mau|duong)\b", q)
        if low or (hypo and re.search(r"\b(nghi|dang|dau hieu|bo qua|tiep tuc|tap luyen|van dong|chay ngay)\b", q)):
            return {"answer": "Hãy dừng vận động và kiểm tra đường huyết nếu có thể. Nếu đo thấy thấp "
                              "và vẫn tỉnh táo, nuốt an toàn, hãy làm theo kế hoạch xử trí hạ đường huyết "
                              "đã được hướng dẫn, chẳng hạn quy tắc 15–15. Nếu lơ mơ, co giật "
                              "hoặc không nuốt an toàn, gọi cấp cứu 115 và không cho ăn uống.",
                    "source": "https://www.cdc.gov/diabetes/treatment/treatment-low-blood-sugar-hypoglycemia.html"}
        if re.search(r"\b(ke don|thuoc gi|thuoc nao|bo lieu|them lieu)\b", q) or (
                re.search(r"\b(insulin|thuoc|metformin)\b", q)
                and re.search(r"\b(ngung|dung han|doi lieu|bo thuoc|lieu|tang|giam|them|chinh)\b", q)):
            return {"answer": "Hãy hỏi bác sĩ hoặc dược sĩ đang theo dõi trước khi dùng, đổi liều "
                              "hoặc ngừng thuốc. Chat chỉ hỗ trợ các câu hỏi về dinh dưỡng."}
        return {"answer": HealthChat._safety(text)}

    # ------------------------------------------------------------ thông báo dùng chung
    def hypo_notice(self, g: float) -> SafetyNotice:
        msg = (
            f"Đường huyết {g:.0f} mg/dL thấp hơn {self.t.hypo_level1:.0f} mg/dL. Hãy xử trí hạ đường huyết theo "
            "hướng dẫn của bác sĩ (ví dụ quy tắc 15-15: dùng khoảng 15 g đường hấp thu nhanh như nước trái cây, "
            "chờ 15 phút rồi đo lại). Ứng dụng tạm dừng gợi ý bữa ăn thường cho tới khi đường huyết về mức an toàn."
        )
        if g < self.t.hypo_level2:
            msg += (
                f" Đường huyết dưới {self.t.hypo_level2:.0f} mg/dL: nếu có triệu chứng nặng (lú lẫn, vã mồ hôi nhiều, "
                "co giật, ngất) hãy gọi cấp cứu 115 hoặc nhờ người hỗ trợ ngay."
            )
        return SafetyNotice(code="S1", level="danger", title="Hạ đường huyết", message=msg)

    def hyper_notice(self, g: float, profile: ProfileIn) -> SafetyNotice:
        msg = (
            f"Đường huyết {g:.0f} mg/dL đang ở mức cao (≥ {self.t.hyper_alert:.0f} mg/dL). "
            "Ứng dụng chỉ đưa ra các lựa chọn ít tinh bột nhất."
        )
        if profile.diabetes_type == "type1" or profile.uses_insulin:
            msg += " Với người dùng insulin / đái tháo đường típ 1, hãy kiểm tra ceton theo hướng dẫn của bác sĩ."
        msg += " Nếu đường huyết cao kéo dài hoặc kèm buồn nôn, nôn, đau bụng, mệt lả, hãy liên hệ cơ sở y tế."
        return SafetyNotice(code="S2", level="warning", title="Đường huyết cao", message=msg)

    # ------------------------------------------------------------ trước khi lập thực đơn
    def pre_check(self, payload: dict) -> dict:
        ctx: GlucoseContext = payload["context"]
        profile: ProfileIn = payload["profile"]
        intent: MealIntent | None = payload.get("intent")
        confirm: bool = payload.get("confirm_unusual", False)
        notices: list[SafetyNotice] = []
        g = ctx.g_pre

        if ctx.unusual and not confirm:
            notices.append(
                SafetyNotice(
                    code="S10",
                    level="warning",
                    title="Cần xác nhận lại chỉ số",
                    message=(
                        f"Giá trị đường huyết {g:.0f} mg/dL nằm ngoài khoảng đo thông thường "
                        f"({self.t.glucose_min_valid:.0f}–{self.t.glucose_max_valid:.0f}). Vui lòng kiểm tra lại đơn vị "
                        "(mg/dL hay mmol/L) và xác nhận trước khi tiếp tục."
                    ),
                )
            )
            return {"action": "NEED_CONFIRMATION", "notices": notices, "low_carb_mode": False, "explore_allowed": False}

        action, low_carb, explore = "PASS", False, True
        if g < self.t.hypo_level1:
            notices.append(self.hypo_notice(g))
            return {"action": "BLOCK", "notices": notices, "low_carb_mode": False, "explore_allowed": False}
        if g >= self.t.hyper_alert:
            notices.append(self.hyper_notice(g, profile))
            action, low_carb, explore = "WARN", True, False
        if g > profile.target_high - 20:
            explore = False
        if intent is not None and intent.medical_flags:
            notices.append(
                SafetyNotice(
                    code="S7",
                    level="info",
                    title="Câu hỏi cần bác sĩ trả lời",
                    message=(
                        "Câu hỏi của bạn có nội dung về thuốc, liều insulin hoặc chẩn đoán. Phần này cần bác sĩ trả lời; "
                        "ứng dụng chỉ hỗ trợ phần dinh dưỡng."
                    ),
                )
            )
        return {"action": action, "notices": notices, "low_carb_mode": low_carb, "explore_allowed": explore}

    # ------------------------------------------------------------ lọc tập hành động an toàn
    def filter(self, payload: dict) -> dict:
        candidates: list[Candidate] = payload["candidates"]
        preds: dict[str, Prediction] = payload["predictions"]
        profile: ProfileIn = payload["profile"]
        prefs: PreferencesIn = payload["preferences"]
        cap: float = payload["cap"]
        enable_s5: bool = payload.get("enable_s5", True)
        low_carb: bool = payload.get("low_carb_mode", False)
        avoid = set(payload.get("avoid", []))
        notices: list[SafetyNotice] = []
        removed = {"S3": 0, "S4": 0, "S5": 0}
        allergens = set(prefs.allergens)
        excluded = set(prefs.excluded_foods) | avoid

        ok: list[Candidate] = []
        for c in candidates:
            foods = [self.catalog.get(it.food_id) for it in c.items]
            if any(f is None or self.catalog.has_allergen(f, allergens) or f["id"] in excluded for f in foods):
                removed["S3"] += 1
                continue
            if c.totals.kcal > cap + 0.5:
                removed["S4"] += 1
                continue
            ok.append(c)

        t_low, t_high = profile.target_low, profile.target_high
        level = "disabled"
        if enable_s5 and ok:
            # Mức chặt: xác suất vượt ngưỡng trên ≤ 20% (mean + 0.84·sd ≤ T_high) và không dự báo dưới ngưỡng dưới
            strict = [
                c
                for c in ok
                if preds[c.candidate_id].g_post_sd is not None
                and preds[c.candidate_id].g_post_mean + Z80_ONE_SIDED * preds[c.candidate_id].g_post_sd <= t_high
                and preds[c.candidate_id].g_post_mean >= t_low
            ]
            if strict:
                safe, level = strict, "strict"
            else:
                relaxed = [c for c in ok if t_low <= preds[c.candidate_id].g_post_mean <= t_high]
                if relaxed:
                    safe, level = relaxed, "relaxed"
                    notices.append(
                        SafetyNotice(
                            code="S5",
                            level="info",
                            title="Dự báo còn bất định",
                            message=("M1 chưa có khoảng dự báo được hiệu chỉnh; giá trị dự báo nằm trong ngưỡng mục tiêu "
                                     "nhưng chưa thể đánh giá xác suất vượt ngưỡng. Hãy đo đường huyết 2 giờ sau ăn."
                                     if any(preds[c.candidate_id].g_post_sd is None for c in relaxed) else
                                     "Giá trị dự báo trung bình nằm trong ngưỡng mục tiêu, nhưng khoảng dự báo còn rộng "
                                     "nên có khả năng vượt ngưỡng. Hãy đo đường huyết 2 giờ sau ăn."),
                        )
                    )
                else:
                    safe = sorted(ok, key=lambda c: preds[c.candidate_id].g_post_mean)[:5]
                    level = "fallback"
                    notices.append(
                        SafetyNotice(
                            code="S5",
                            level="warning",
                            title="Mọi lựa chọn đều được dự báo vượt ngưỡng",
                            message=(
                                "Với đường huyết hiện tại, mọi lựa chọn đều được dự báo vượt ngưỡng mục tiêu. Dưới đây là các "
                                "lựa chọn ít làm tăng đường huyết nhất. Cân nhắc giảm thêm tinh bột và trao đổi với bác sĩ nếu "
                                "tình trạng này lặp lại."
                            ),
                        )
                    )
            removed["S5"] = len(ok) - len(safe)
        else:
            safe = ok

        if low_carb and safe:
            safe = sorted(safe, key=lambda c: c.totals.avail_carb_g)
            safe = safe[: max(3, len(safe) * 3 // 10)]
        return {"safe": safe, "removed": removed, "level": level, "notices": notices}

    # ------------------------------------------------------------ kiểm tra cuối
    def post_check(self, payload: dict) -> dict:
        report: Report = payload["report"]
        profile: ProfileIn = payload["profile"]
        prefs: PreferencesIn = payload["preferences"]
        cap: float = payload["cap"]
        g_pre: float = payload["g_pre"]
        avoid = set(payload.get("avoid", []))
        violations: list[str] = []
        fatal = False
        allergens = set(prefs.allergens)
        excluded = set(prefs.excluded_foods) | avoid

        for opt in report.options:
            total = 0.0
            for it in opt.candidate.items:
                food = self.catalog.get(it.food_id)
                if food is None:
                    violations.append(f"S11: món không có trong CSDL ({it.food_id})")
                    fatal = True
                    continue
                if self.catalog.has_allergen(food, allergens):
                    violations.append(f"S3: {food['name']} chứa chất gây dị ứng")
                    fatal = True
                if food["id"] in excluded:
                    violations.append(f"S3: {food['name']} nằm trong danh sách không ăn")
                    fatal = True
                expected_kcal = food["kcal"] * it.grams / 100
                if abs(expected_kcal - it.kcal) > 1.0:
                    violations.append(f"S11: kcal của {food['name']} không khớp CSDL")
                    fatal = True
                total += it.kcal
            if abs(total - opt.candidate.totals.kcal) > 1.5:
                violations.append("S11: tổng kcal không khớp")
                fatal = True
            if opt.candidate.totals.kcal > cap + 0.5:
                violations.append("S4: vượt lượng calo còn lại")
                fatal = True
            # S8 / S11: mọi trích dẫn phải tồn tại trong kho tài liệu
            valid = [e for e in opt.explanation.evidence if self.retriever.get(e.chunk_id) is not None]
            if len(valid) != len(opt.explanation.evidence):
                violations.append("S8: loại bỏ trích dẫn không có trong kho")
                opt.explanation.evidence = valid

        # S9: lời khuyên vận động
        kept = []
        for adv in report.advice:
            if adv.kind == "activity":
                if g_pre < self.t.hypo_level1 or (profile.risky_hypo_meds and g_pre < self.t.exercise_min_gpre_risky_meds):
                    violations.append("S9: bỏ gợi ý vận động do nguy cơ hạ đường huyết")
                    continue
                if profile.risky_hypo_meds and "đo đường huyết trước" not in adv.text:
                    adv.text += (
                        " Bạn đang dùng thuốc có nguy cơ gây hạ đường huyết: hãy đo đường huyết trước khi vận động "
                        "và mang theo đồ ngọt dự phòng."
                    )
            if adv.evidence_chunk_id and self.retriever.get(adv.evidence_chunk_id) is None:
                adv.evidence_chunk_id = None
                violations.append("S8: bỏ trích dẫn không hợp lệ trong lời khuyên")
            kept.append(adv)
        report.advice = kept

        if fatal:
            report.options = []
            report.status = "BLOCKED"
            report.safety_notices.append(
                SafetyNotice(
                    code="S11",
                    level="danger",
                    title="Không thể đưa ra gợi ý",
                    message="Kiểm tra an toàn cuối cùng phát hiện lỗi dữ liệu, nên hệ thống không hiển thị gợi ý lần này.",
                )
            )
        return {"report": report, "violations": violations}

    # ------------------------------------------------------------ sau bữa ăn
    def feedback_check(self, payload: dict) -> dict:
        g_post: float = payload["g_post"]
        rating_type: str = payload["rating_type"]
        profile: ProfileIn = payload["profile"]
        notices: list[SafetyNotice] = []
        if rating_type == "nausea":
            msg = (
                "Bạn báo buồn nôn hoặc nôn sau bữa ăn. Nếu tình trạng kéo dài, kèm đau bụng, mệt lả, thở nhanh "
                "hoặc đường huyết cao, hãy liên hệ cơ sở y tế."
            )
            if profile.diabetes_type == "type1" or profile.uses_insulin:
                msg += " Với người dùng insulin / típ 1, nôn ói có thể liên quan nhiễm toan ceton: hãy kiểm tra ceton và gọi bác sĩ."
            notices.append(SafetyNotice(code="S6", level="danger", title="Theo dõi triệu chứng", message=msg))
        if g_post < self.t.hypo_level1:
            notices.append(self.hypo_notice(g_post))
        elif g_post >= self.t.hyper_alert:
            notices.append(self.hyper_notice(g_post, profile))
        elif g_post > profile.target_high:
            notices.append(
                SafetyNotice(
                    code="INFO",
                    level="info",
                    title="Vượt ngưỡng mục tiêu",
                    message=(
                        f"Đường huyết sau ăn {g_post:.0f} mg/dL cao hơn ngưỡng {profile.target_high} mg/dL. "
                        "Hệ thống sẽ ghi nhận để điều chỉnh các gợi ý sau."
                    ),
                )
            )
        return {"notices": notices}
