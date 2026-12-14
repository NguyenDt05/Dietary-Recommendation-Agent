"""Coordinator: điều phối luồng xử lý, kiểm tra đầu ra, timeout, fallback và audit log.

Cấu trúc tập trung (hình sao): mọi thông điệp giữa các agent đi qua Coordinator.
"""

from __future__ import annotations

import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from contextvars import copy_context
from dataclasses import dataclass
from datetime import datetime

from ..catalog import FoodCatalog
from ..config import DISCLAIMER, MEAL_LABELS, Settings
from ..db import Database
from ..ml.features import predictor_x
from ..ml.reward import reward as compute_reward
from ..ml.reward import satisfaction_from_feedback
from ..nutrition import item_nutrition, plan_totals, to_mgdl, verified_gi, walking_minutes_for
from ..telemetry import call_id, parent_call_id
from ..schemas import (
    AdviceItem,
    CalorieStatus,
    Candidate,
    Explanation,
    FeedbackIn,
    MealIntent,
    MealLogIn,
    MealOption,
    PreferencesIn,
    ProfileIn,
    RecommendationRequest,
    Report,
    SafetyNotice,
)
from .base import Agent, AgentError, Message


class AgentCallError(AgentError):
    pass


@dataclass
class CoordinatorConfig:
    policy: str = "learned"  # learned | rule (baseline không học)
    scope: str = "personal"  # personal | global (baseline không cá nhân hoá)
    learning: bool = True
    enable_s5: bool = True  # tắt chỉ để đo giá trị của bộ lọc trong mô phỏng
    explain: bool = True
    use_llm: bool = True


class Coordinator:
    name = "coordinator"

    def __init__(
        self,
        db: Database,
        catalog: FoodCatalog,
        agents: dict[str, Agent],
        settings: Settings,
        config: CoordinatorConfig | None = None,
    ):
        self.db = db
        self.catalog = catalog
        self.agents = agents
        self.settings = settings
        self.config = config or CoordinatorConfig()
        self.timeout_s = settings.agent_timeout_s
        self._executor = ThreadPoolExecutor(max_workers=8, thread_name_prefix="agent")
        self._chat_executor = ThreadPoolExecutor(max_workers=4, thread_name_prefix="chat")

    # ------------------------------------------------------------ gọi agent
    def call(self, agent_name: str, msg_type: str, payload: dict, task_id: str) -> dict:
        agent = self.agents[agent_name]
        msg = Message(
            sender=self.name,
            receiver=agent_name,
            type=msg_type,
            payload=payload,
            task_id=task_id,
            timeout_ms=int(self.timeout_s * 1000),
        )
        if self.db.observer is None:
            return self._dispatch(agent, msg)
        parent = parent_call_id.set(call_id.get())
        current = call_id.set(msg.message_id)
        try:
            self.db.observe("agent_start", task_id=task_id, receiver=agent_name, type=msg_type)
            return self._dispatch(agent, msg)
        finally:
            call_id.reset(current)
            parent_call_id.reset(parent)

    def _dispatch(self, agent: Agent, msg: Message) -> dict:
        agent_name, msg_type, task_id = msg.receiver, msg.type, msg.task_id
        start = time.perf_counter()
        try:
            executor = self._chat_executor if agent_name == "chatbot" else self._executor
            future = executor.submit(copy_context().run, agent.handle, msg)
            response = future.result(timeout=self.timeout_s)
            if response.type != f"{msg_type}_RESULT" or response.sender != agent_name:
                raise AgentCallError("INVALID_RESPONSE", f"{agent_name} trả về {response.type}")
        except FutureTimeout:
            self.db.audit(task_id, self.name, agent_name, msg_type, False, (time.perf_counter() - start) * 1000, "TIMEOUT")
            raise AgentCallError("TIMEOUT", f"{agent_name} quá thời gian {self.timeout_s}s")
        except AgentError as exc:
            self.db.audit(task_id, self.name, agent_name, msg_type, False, (time.perf_counter() - start) * 1000, exc.code)
            raise
        except Exception as exc:  # lỗi không lường trước trong agent
            self.db.audit(
                task_id, self.name, agent_name, msg_type, False, (time.perf_counter() - start) * 1000, type(exc).__name__
            )
            raise AgentCallError("INTERNAL", f"{agent_name}: {type(exc).__name__}: {exc}") from exc
        self.db.audit(task_id, self.name, agent_name, msg_type, True, (time.perf_counter() - start) * 1000)
        return response.payload

    def shutdown(self) -> None:
        self._chat_executor.shutdown(wait=False, cancel_futures=True)
        self._executor.shutdown(wait=False, cancel_futures=True)

    def chat(self, request) -> dict:
        task_id = "chat-" + uuid.uuid4().hex[:10]
        payload = request.model_dump()
        payload["task_id"] = task_id
        payload["_deadline"] = time.monotonic() + self.timeout_s
        return self.call("chatbot", "REPLY", payload, task_id)

    # ------------------------------------------------------------ luồng gợi ý trước bữa ăn
    def recommend(self, user_id: int, req: RecommendationRequest, now: datetime | None = None,
                  persist: bool = True, polish_report: bool | None = None, offline: bool = False) -> Report:
        if offline:
            polish_report = False
        now = now or datetime.now().astimezone()
        task_id = "rec-" + uuid.uuid4().hex[:10]
        cfg = self.config
        notes: list[str] = []

        info = self.call("profile", "GET_PROFILE", {"user_id": user_id, "now": now}, task_id)
        profile: ProfileIn = info["profile"]
        prefs: PreferencesIn = info["preferences"]
        ledger = info["ledger"]

        gctx = self.call(
            "glucose_context",
            "BUILD_CONTEXT",
            {"user_id": user_id, "now": now, "g_pre": req.g_pre, "unit": req.g_pre_unit, "use_cgm": req.use_cgm},
            task_id,
        )["context"]

        intent = MealIntent(source="none")
        if req.question:
            try:
                res = self.call("intent", "PARSE_INTENT",
                                {"question": req.question, "use_llm": cfg.use_llm and not offline}, task_id)
                intent = res["intent"]
                if res.get("llm_error"):
                    self.db.observe("fallback", task_id=task_id, reason="intent_rule")
                    notes.append("Không dùng được LLM để hiểu câu hỏi, đã chuyển sang phân tích bằng luật.")
            except AgentError:
                self.db.observe("fallback", task_id=task_id, reason="intent_error")
                notes.append("Không phân tích được câu hỏi; gợi ý dựa trên bữa ăn đã chọn.")
            if intent.meal_type and intent.meal_type != req.meal_type:
                notes.append(
                    f"Câu hỏi nhắc tới {MEAL_LABELS[intent.meal_type]} nhưng bạn đã chọn {MEAL_LABELS[req.meal_type]}; "
                    "hệ thống dùng bữa bạn đã chọn."
                )

        base = dict(
            report_id=task_id,
            user_id=user_id,
            meal_type=req.meal_type,
            created_at=now.isoformat(timespec="seconds"),
            intent=intent if req.question else None,
            glucose=gctx,
            disclaimer=DISCLAIMER,
        )

        pre = self.call(
            "safety",
            "PRE_CHECK",
            {"context": gctx, "profile": profile, "intent": intent, "confirm_unusual": req.confirm_unusual},
            task_id,
        )
        notices: list[SafetyNotice] = list(pre["notices"])
        if pre["action"] == "NEED_CONFIRMATION":
            report = Report(status="NEED_CONFIRMATION", safety_notices=notices, **base)
            return self._finish(report, profile, ledger, [], {}, task_id, now, save=False,
                                polish=polish_report, insulin_units=req.insulin_units)

        if persist and not offline:
            self.db.add_glucose(user_id, gctx.g_pre, gctx.source, "pre", now)

        if pre["action"] == "BLOCK":
            report = Report(status="BLOCKED", safety_notices=notices, **base)
            report.advice = self._topic_advice(["hypo"], task_id)
            return self._finish(report, profile, ledger, [], {}, task_id, now, save=persist,
                                polish=polish_report, insulin_units=req.insulin_units)

        plan = self.call(
            "meal_planner",
            "GENERATE",
            {
                "profile": profile,
                "preferences": prefs,
                "intent": intent,
                "meal_type": req.meal_type,
                "remaining_kcal": ledger["remaining"],
                "recent_foods": info["recent_foods"],
                "low_carb_mode": pre["low_carb_mode"],
                "require_requested": offline,
            },
            task_id,
        )
        candidates: list[Candidate] = plan["candidates"]
        diag = plan["diagnostics"]
        for blocked in diag.get("must_blocked", []):
            notes.append(f"Món bạn muốn ({', '.join(blocked)}) bị loại do dị ứng hoặc nằm trong danh sách không ăn.")
        notes.extend(diag.get("notes", []))
        cap = plan["cap"]
        meal_budget = plan["meal_budget"]

        if not candidates:
            report = Report(status="NO_CANDIDATES", safety_notices=notices, notes=notes, **base)
            return self._finish(report, profile, ledger, [], {}, task_id, now, meal_budget=meal_budget,
                                save=persist, polish=polish_report, insulin_units=req.insulin_units)
        
# // Coordinator gửi thông điệp dự báo
        pred_payload = {
            "user_id": user_id,
            "profile": profile,
            "candidates": candidates,
            "g_pre": gctx.g_pre,
            "meal_type": req.meal_type,
            "insulin_units": req.insulin_units,
            "scope": cfg.scope,
            "learning": cfg.learning,
            "task_id": task_id,
        }
        try:
            pred = self.call("glucose_predictor", "PREDICT", pred_payload, task_id)
        except AgentError:
            self.db.observe("fallback", task_id=task_id, reason="predictor_population")
            notes.append("Mô hình cá nhân gặp lỗi; dùng mô hình quần thể ban đầu (độ tin cậy thấp).")
            pred = self.call("glucose_predictor", "PREDICT", {**pred_payload, "learning": False}, task_id)
            for p in pred["predictions"].values():
                p.confidence = "thấp"
        predictions = pred["predictions"]

        filt = self.call(
            "safety",
            "FILTER",
            {
                "candidates": candidates,
                "predictions": predictions,
                "profile": profile,
                "preferences": prefs,
                "cap": cap,
                "enable_s5": offline or cfg.enable_s5,
                "low_carb_mode": pre["low_carb_mode"],
                "avoid": intent.avoid,
            },
            task_id,
        )
        safe: list[Candidate] = filt["safe"]
        notices.extend(filt["notices"])
        if not safe:
            report = Report(status="NO_CANDIDATES", safety_notices=notices, notes=notes, **base)
            return self._finish(report, profile, ledger, [], {}, task_id, now, meal_budget=meal_budget,
                                save=persist, polish=polish_report, insulin_units=req.insulin_units)

        explore = pre["explore_allowed"] and filt["level"] in ("strict", "disabled")
        try:
            ranked = self.call(
                "recommender",
                "RANK",
                {
                    "user_id": user_id,
                    "profile": profile,
                    "preferences": prefs,
                    "candidates": safe,
                    "predictions": predictions,
                    "explore": explore,
                    "policy": cfg.policy,
                    "scope": cfg.scope,
                    "learning": cfg.learning,
                    "meal_budget": meal_budget,
                    "recent_foods": info["recent_foods"],
                },
                task_id,
            )
            ranked_list, rec_version = ranked["ranked"], ranked["model_version"]
        except AgentError:
            self.db.observe("fallback", task_id=task_id, reason="rank_rule")
            notes.append("Bộ gợi ý gặp lỗi; xếp hạng theo luật (GL thấp, hợp khẩu vị).")
            fallback = sorted(safe, key=lambda c: (c.totals.gl - 5 * c.prior_taste))[:3]
            labels = ["Đề xuất chính", "Lựa chọn quen thuộc", "Lựa chọn khác để đổi vị"]
            ranked_list = [
                {"candidate_id": c.candidate_id, "label": labels[i], "score": 0.0, "satisfaction_estimate": 0.5}
                for i, c in enumerate(fallback)
            ]
            rec_version = "fallback-rule"

        by_id = {c.candidate_id: c for c in safe}
        options = [
            MealOption(
                label=r["label"],
                candidate=by_id[r["candidate_id"]],
                prediction=predictions[r["candidate_id"]],
                satisfaction_estimate=r["satisfaction_estimate"],
                score=r["score"],
            )
            for r in ranked_list
        ]

        if cfg.explain:
            try:
                exp = self.call("knowledge", "EXPLAIN", {"candidates": [o.candidate for o in options]}, task_id)
                for o in options:
                    o.explanation = exp["explanations"].get(o.candidate.candidate_id, Explanation())
            except AgentError:
                self.db.observe("fallback", task_id=task_id, reason="knowledge_unavailable")
                notes.append("Không lấy được giải thích từ đồ thị tri thức / tài liệu.")

        status = "WARNING" if any(n.level in ("warning", "danger") for n in notices) else "OK"
        report = Report(status=status, safety_notices=notices, options=options, notes=notes, **base)
        report.advice = self._build_advice(report, profile, prefs, ledger, meal_budget, task_id)

        post = self.call(
            "safety",
            "POST_CHECK",
            {
                "report": report,
                "profile": profile,
                "preferences": prefs,
                "cap": cap,
                "g_pre": gctx.g_pre,
                "avoid": intent.avoid,
            },
            task_id,
        )
        report = post["report"]
        versions = {"predictor": pred["model_version"], "recommender": rec_version, "s5_level": filt["level"]}
        features = {cid: pred["features"][cid] for cid in by_id}
        return self._finish(
            report,
            profile,
            ledger,
            report.options,
            features,
            task_id,
            now,
            meal_budget=meal_budget,
            versions=versions,
            save=persist,
            polish=polish_report,
            insulin_units=req.insulin_units,
        )

    def revise_chat_plan(self, source: Report, items: list[tuple[str, float]], task_id: str,
                         g_pre: float | None = None) -> tuple[Report | None, str | None]:
        """Re-evaluate a chat draft against the current profile and calorie ledger."""
        now = datetime.now().astimezone()
        info = self.call("profile", "GET_PROFILE", {"user_id": source.user_id, "now": now}, task_id)
        profile, prefs, ledger = info["profile"], info["preferences"], info["ledger"]
        if source.glucose is None:
            return None, "Cần chỉ số đường huyết trước ăn để kiểm tra lại mâm."
        recent = self.db.recent_glucose(source.user_id, limit=1)
        if g_pre is None and recent:
            age = (now - datetime.fromisoformat(recent[0]["ts"])).total_seconds()
            if 0 <= age <= 7200:
                g_pre = recent[0]["value_mgdl"]
        context = self.call("glucose_context", "BUILD_CONTEXT",
                            {"user_id": source.user_id, "now": now,
                             "g_pre": g_pre if g_pre is not None else source.glucose.g_pre}, task_id)["context"]
        intent = source.intent or MealIntent()
        pre = self.call("safety", "PRE_CHECK", {"context": context, "profile": profile, "intent": intent}, task_id)
        if pre["action"] in {"BLOCK", "NEED_CONFIRMATION"}:
            return None, " ".join(n.message for n in pre["notices"])
        draft = self.call("meal_planner", "BUILD_DRAFT",
                          {"items": items, "meal_type": source.meal_type, "profile": profile, "preferences": prefs,
                           "remaining_kcal": ledger["remaining"], "recent_foods": info["recent_foods"],
                           "avoid": intent.avoid}, task_id)
        candidate = draft["candidate"]
        if candidate is None:
            return None, draft["reason"]
        if pre["low_carb_mode"] and candidate.totals.avail_carb_g > source.options[0].candidate.totals.avail_carb_g:
            return None, "Đường huyết hiện đang cao. Phương án này làm tăng tinh bột khả dụng nên không được áp dụng."
        rec = self.db.get_recommendation(source.report_id)
        prediction = self.call("glucose_predictor", "PREDICT",
                               {"user_id": source.user_id, "profile": profile, "candidates": [candidate],
                                "g_pre": context.g_pre, "meal_type": source.meal_type, "scope": self.config.scope,
                                "insulin_units": rec["context"].get("insulin_units") if rec else None,
                                "learning": self.config.learning, "task_id": task_id}, task_id)["predictions"]
        filtered = self.call("safety", "FILTER",
                             {"candidates": [candidate], "predictions": prediction, "profile": profile,
                              "preferences": prefs, "cap": draft["cap"], "enable_s5": True,
                              "low_carb_mode": pre["low_carb_mode"], "avoid": intent.avoid}, task_id)
        if not filtered["safe"] or filtered["level"] == "fallback":
            messages = [n.message for n in filtered["notices"]]
            if messages and filtered["level"] == "fallback":
                return None, "Dự báo trung bình nằm ngoài ngưỡng đường huyết đã đặt. Hãy chọn khẩu phần khác."
            return None, " ".join(messages) or "Mâm không vượt qua kiểm tra an toàn."
        explanation = self.call("knowledge", "EXPLAIN", {"candidates": [candidate]}, task_id)["explanations"]
        notices = [*pre["notices"], *filtered["notices"]]
        option = MealOption(label="Mâm đang xem", candidate=candidate, prediction=prediction[candidate.candidate_id],
                            explanation=explanation.get(candidate.candidate_id, Explanation()),
                            satisfaction_estimate=0.5, score=0.0)
        report = Report(report_id=source.report_id, user_id=source.user_id, meal_type=source.meal_type,
                        created_at=now.isoformat(timespec="seconds"), glucose=context, intent=source.intent,
                        status="WARNING" if pre["action"] == "WARN" else "OK", disclaimer=DISCLAIMER,
                        options=[option], safety_notices=notices)
        report = self.call("safety", "POST_CHECK",
                           {"report": report, "profile": profile, "preferences": prefs, "cap": draft["cap"],
                            "g_pre": context.g_pre, "avoid": intent.avoid}, task_id)["report"]
        if not report.options:
            return None, " ".join(n.message for n in report.safety_notices)
        return self._finish(report, profile, ledger, report.options, {}, task_id, now,
                            meal_budget=draft["meal_budget"], save=False, polish=False), None

    # ------------------------------------------------------------ hoàn tất báo cáo
    def _finish(
        self,
        report: Report,
        profile: ProfileIn,
        ledger: dict,
        options: list[MealOption],
        features: dict,
        task_id: str,
        now: datetime,
        meal_budget: float | None = None,
        versions: dict | None = None,
        save: bool = True,
        polish: bool | None = None,
        insulin_units: float | None = None,
    ) -> Report:
        this_meal = options[0].candidate.totals.kcal if options else 0.0
        report.calories = CalorieStatus(
            cmax=profile.cmax_kcal,
            consumed_today=ledger["consumed"],
            this_meal=this_meal,
            remaining_after=round(ledger["remaining"] - this_meal, 1),
            meal_budget=round(meal_budget or 0.0, 1),
        )
        try:
            comp = self.call(
                "report_composer",
                "COMPOSE",
                {"report": report, "polish": self.config.use_llm and self.settings.llm_polish_report
                 if polish is None else polish},
                task_id,
            )
            report.narrative, report.narrative_source = comp["narrative"], comp["source"]
            if comp.get("llm_error") and self.config.use_llm:
                self.db.observe("fallback", task_id=task_id, reason="composer_template")
                report.notes.append("Lời văn dùng mẫu câu có sẵn (LLM không khả dụng hoặc bản viết lại bị loại).")
        except AgentError:
            self.db.observe("fallback", task_id=task_id, reason="composer_error")
            report.narrative = "Đã có gợi ý, xem chi tiết bên dưới."
        if save:
            stored_options = [
                {
                    "candidate_id": o.candidate.candidate_id,
                    "label": o.label,
                    "items": [it.model_dump() for it in o.candidate.items],
                    "totals": o.candidate.totals.model_dump(),
                    "predicted_mean": o.prediction.g_post_mean,
                    "features": features.get(o.candidate.candidate_id),
                }
                for o in options
            ]
            context = {
                "g_pre": report.glucose.g_pre if report.glucose else None,
                "meal_type": report.meal_type,
                "insulin_units": insulin_units,
            }
            self.db.save_recommendation(
                task_id,
                report.user_id,
                report.meal_type,
                report.status,
                context,
                report.model_dump(mode="json"),
                stored_options,
                versions or {},
                now,
            )
        return report

    # ------------------------------------------------------------ lời khuyên
    def _topic_advice(self, topics: list[str], task_id: str) -> list[AdviceItem]:
        try:
            ev = self.call("knowledge", "TOPIC_EVIDENCE", {"topics": topics}, task_id)["evidence"]
        except AgentError:
            ev = {}
        out = []
        if "hypo" in topics:
            e = ev.get("hypo")
            out.append(
                AdviceItem(
                    kind="general",
                    text="Sau khi đường huyết trở lại mức an toàn, hãy ăn một bữa chính hoặc bữa phụ và đo lại đường huyết.",
                    evidence_chunk_id=e.chunk_id if e else None,
                )
            )
        return out

    def _build_advice(
        self,
        report: Report,
        profile: ProfileIn,
        prefs: PreferencesIn,
        ledger: dict,
        meal_budget: float,
        task_id: str,
    ) -> list[AdviceItem]:
        if not report.options:
            return []
        opt = report.options[0]
        items = {it.role: it for it in opt.candidate.items}
        topics = ["activity"]
        if {"carb", "protein", "veg"} <= items.keys():
            topics.append("food_order")
        try:
            ev = self.call("knowledge", "TOPIC_EVIDENCE", {"topics": topics}, task_id)["evidence"]
        except AgentError:
            ev = {}
        advice: list[AdviceItem] = []

        if "food_order" in topics:
            e = ev.get("food_order")
            advice.append(
                AdviceItem(
                    kind="food_order",
                    text=(
                        f"Nên ăn {items['veg'].name.lower()} và {items['protein'].name.lower()} trước, "
                        f"sau đó mới ăn {items['carb'].name.lower()}."
                    ),
                    evidence_chunk_id=e.chunk_id if e else None,
                )
            )

        carb = items.get("carb")
        if carb:
            food = self.catalog.get(carb.food_id)
            gi = verified_gi(food) if food else None
            if gi is not None and gi >= 70:
                advice.append(
                    AdviceItem(
                        kind="portion",
                        text=f"{carb.name} có GI cao nên khẩu phần được giữ ở {carb.grams:g} g; không nên ăn thêm.",
                    )
                )

        if report.meal_type != "snack":
            fruit = self._pick_fruit(prefs)
            if fruit:
                grams = fruit["default_portion"]
                kcal = item_nutrition(fruit, grams)["kcal"]
                minutes = walking_minutes_for(kcal, profile.weight_kg)
                e = ev.get("activity")
                advice.append(
                    AdviceItem(
                        kind="activity",
                        text=(
                            f"Nếu muốn ăn thêm {fruit['name'].lower()} ({grams:g} g, khoảng {kcal:.0f} kcal), bạn có thể "
                            f"đi bộ nhẹ khoảng {minutes} phút sau bữa ăn để bù phần năng lượng này."
                        ),
                        evidence_chunk_id=e.chunk_id if e else None,
                    )
                )

        remaining_after = ledger["remaining"] - opt.candidate.totals.kcal
        if remaining_after < 0.15 * profile.cmax_kcal and report.meal_type != "dinner":
            advice.append(
                AdviceItem(
                    kind="calorie",
                    text=(
                        f"Sau bữa này bạn chỉ còn khoảng {max(remaining_after, 0):.0f} kcal cho cả ngày; "
                        "hãy ưu tiên rau và món đạm nạc cho các bữa sau."
                    ),
                )
            )
        return advice

    def _pick_fruit(self, prefs: PreferencesIn) -> dict | None:
        allergens = set(prefs.allergens)
        excluded = set(prefs.excluded_foods)
        fruits = [
            f for f in self.catalog.group("fruit") if not self.catalog.has_allergen(f, allergens) and f["id"] not in excluded
        ]
        if not fruits:
            return None
        liked = [f for f in fruits if f["id"] in prefs.liked_foods or prefs.ratings.get(f["id"], 0) > 0]
        if liked:
            return liked[0]
        return next((f for f in fruits if f["id"] == "F_DUA_HAU"), fruits[0])

    # ------------------------------------------------------------ ghi nhận bữa ăn thực tế
    def log_meal(self, rec_id: str, log: MealLogIn, now: datetime | None = None,
                 chat_version: tuple[str, int] | None = None) -> dict:
        now = now or datetime.now().astimezone()
        rec = self.db.get_recommendation(rec_id)
        if rec is None:
            raise AgentError("NOT_FOUND", "Không tìm thấy gợi ý")
        if rec["status"] not in ("OK", "WARNING") or not rec["options"]:
            raise AgentError("NOT_ALLOWED", "Gợi ý này không có mâm để ghi nhận")
        if self.db.meal_log_exists_for_rec(rec_id):
            raise AgentError("ALREADY_LOGGED", "Bữa ăn của gợi ý này đã được ghi nhận")
        ctx = rec["context"]
        adherence, index, predicted = log.adherence, log.option_index, None
        if adherence in ("FOLLOWED", "ALTERNATIVE"):
            if index is None or index >= len(rec["options"]):
                raise AgentError("INVALID_OPTION", "Lựa chọn không hợp lệ")
            opt = rec["options"][index]
            items, totals, predicted = opt["items"], opt["totals"], opt["predicted_mean"]
            adherence = "FOLLOWED" if index == 0 else "ALTERNATIVE"
        else:
            pairs, items = [], []
            for it in log.items:
                food = self.catalog.get(it.food_id)
                if food is None:
                    raise AgentError("UNKNOWN_FOOD", f"Không có món {it.food_id} trong CSDL")
                n = item_nutrition(food, it.grams)
                pairs.append((food, it.grams))
                items.append(
                    {
                        "food_id": food["id"],
                        "name": food["name"],
                        "grams": it.grams,
                        "role": food["group"],
                        "kcal": round(n["kcal"], 1),
                    }
                )
            totals = plan_totals(pairs)
            index = None
        meal_log_id = self.db.add_meal_log(
            rec["user_id"],
            rec_id,
            rec["meal_type"],
            adherence,
            index,
            items,
            totals,
            ctx["g_pre"],
            predicted,
            ctx.get("insulin_units"),
            now,
            chat_version=chat_version,
        )
        if not meal_log_id:
            if self.db.meal_log_exists_for_rec(rec_id):
                raise AgentError("ALREADY_LOGGED", "Bữa ăn của gợi ý này đã được ghi nhận")
            raise AgentError("STALE_PLAN", "Mâm đã thay đổi, hãy kiểm tra lại lựa chọn")
        profile = ProfileIn(**self.db.get_profile(rec["user_id"]))
        ledger = self.call(
            "profile", "CALORIE_LEDGER", {"user_id": rec["user_id"], "now": now, "cmax": profile.cmax_kcal}, rec_id
        )
        return {"meal_log_id": meal_log_id, "adherence": adherence, "kcal": totals["kcal"], "ledger": ledger}

    # ------------------------------------------------------------ phản hồi sau bữa ăn và học
    def submit_feedback(self, meal_log_id: int, fb: FeedbackIn, now: datetime | None = None) -> dict:
        now = now or datetime.now().astimezone()
        cfg = self.config
        task_id = f"fb-{meal_log_id}-{uuid.uuid4().hex[:6]}"
        meal = self.db.get_meal_log(meal_log_id)
        if meal is None:
            raise AgentError("NOT_FOUND", "Không tìm thấy bữa ăn")
        if self.db.feedback_exists(meal_log_id):
            raise AgentError("ALREADY_SUBMITTED", "Bữa ăn này đã có phản hồi")
        user_id = meal["user_id"]
        profile = ProfileIn(**self.db.get_profile(user_id))
        prefs = PreferencesIn(**(self.db.get_preferences(user_id) or {}))
        g_post = to_mgdl(fb.g_post, fb.g_post_unit)
        t = self.settings.safety
        if not (t.glucose_min_valid <= g_post <= t.glucose_max_valid):
            raise AgentError("INVALID_VALUE", f"Giá trị đường huyết {g_post:.0f} mg/dL không hợp lệ")
        self.db.add_glucose(user_id, g_post, "manual", "post", now)

        check = self.call(
            "safety", "FEEDBACK_CHECK", {"g_post": g_post, "rating_type": fb.rating_type, "profile": profile}, task_id
        )
        satisfaction = satisfaction_from_feedback(fb.rating_type, fb.stars)

        predictor_result = None
        use_for_predictor = cfg.learning and fb.rating_type not in ("nausea", "abandoned")
        if use_for_predictor:
            x = predictor_x(meal["totals"], meal["meal_type"], meal["g_pre"], meal["insulin_units"])
            predictor_result = self.call(
                "glucose_predictor",
                "UPDATE",
                {
                    "user_id": user_id,
                    "profile": profile,
                    "features": x.tolist(),
                    "delta": g_post - meal["g_pre"],
                    "scope": cfg.scope,
                },
                task_id,
            )

        bandit_result = None
        use_for_bandit = (
            cfg.learning
            and cfg.policy == "learned"
            and satisfaction is not None
            and meal["adherence"] in ("FOLLOWED", "ALTERNATIVE")
        )
        if use_for_bandit:
            bandit_result = self.call(
                "recommender",
                "UPDATE",
                {
                    "user_id": user_id,
                    "preferences": prefs,
                    "items": meal["items"],
                    "satisfaction": satisfaction,
                    "scope": cfg.scope,
                },
                task_id,
            )

        day = self.db.meals_on_date(user_id, meal["eaten_at"][:10])
        over_cmax = sum(m["totals"]["kcal"] for m in day) > profile.cmax_kcal
        r = (
            compute_reward(g_post, satisfaction, profile.target_low, profile.target_high, over_cmax, self.settings.reward)
            if satisfaction is not None
            else None
        )
        self.db.add_feedback(
            meal_log_id,
            user_id,
            g_post,
            fb.rating_type,
            fb.stars,
            satisfaction,
            r,
            use_for_bandit,
            use_for_predictor,
            now,
        )
        return {
            "meal_log_id": meal_log_id,
            "g_post": round(g_post, 1),
            "predicted_mean": meal["predicted_mean"],
            "prediction_error": round(g_post - meal["predicted_mean"], 1) if meal["predicted_mean"] is not None else None,
            "satisfaction": satisfaction,
            "reward": r,
            "notices": [n.model_dump() for n in check["notices"]],
            "predictor_update": predictor_result,
            "bandit_update": bandit_result,
        }
