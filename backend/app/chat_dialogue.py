"""Server-owned dialogue state and local task routing for the offline chat profile."""

from __future__ import annotations

import re
import time
from datetime import datetime

from .agents.base import AgentError
from .chat_language import AMOUNT, EDITS, explicit_intent, folded, mentions, resolve_amount
from .nutrition import item_nutrition, verified_gi
from .schemas import MealLogIn, RecommendationRequest, Report

SESSION_TTL = 86400
MAX_VERSIONS = 24
RESTORE = re.compile(r"\b(quay (?:tro )?lai|hoan tac|lay lai|khoi phuc|tro ve)\b")
FIRST = re.compile(r"\b(ban dau|dau tien|ban goc)\b")
PREVIOUS = re.compile(r"\b(ban truoc|mam truoc|phuong an truoc|lien truoc)\b")
LOG = re.compile(r"\b(ghi nhan|ghi lai|luu|nhat ky)\b.{0,35}\b(da an|bua an|nhat ky)\b")
REFERENCE = re.compile(r"\b(mon do|mon nay|mon vua nhac|phan nay|phan do|phan nua|nua qua|khau phan do|khau phan hien tai)\b")
IMPLICIT_EDIT = re.compile(r"^(?:(?:neu|chi|vay|thi|minh)\s+)*(?:an nua|doi sang|thay bang|"
                           r"chuyen sang|giam xuong|tang len|giam khau phan|tang khau phan|chinh khau phan)\b")
ROLE = {"trai cay": "fruit", "hoa qua": "fruit", "mon dam": "protein", "tinh bot": "carb",
        "mon rau": "veg"}
MEALS = {"bua sang": "breakfast", "bua trua": "lunch", "bua toi": "dinner", "bua phu": "snack",
         "mam phu": "snack", "bua xe": "snack"}
NUTRIENTS = {"calo": "kcal", "kcal": "kcal", "carb": "carb_g", "tinh bot": "carb_g",
             "dam": "protein_g", "protein": "protein_g", "xo": "fiber_g", "beo": "fat_g", "gl": "gl"}
EDIT_SIGNALS = {
    "FOOD_SUBSTITUTION": r"\b(thay|doi|chuyen|the cho|bu vao)\b",
    "FOOD_ADDITION": r"\b(them|kem|bo sung|cong)\b",
    "FOOD_REMOVAL": r"\b(bo|bot|cat|loai|xoa|lay ra|khong lay)\b",
    "PORTION_INCREASE": r"\b(tang|nhieu hon|lon hon|nang|noi|nhinh hon)\b",
    "PORTION_DECREASE": r"\b(giam|ha|it hon|nua|bot|thu nho|nho hon)\b",
    "PORTION_CHANGE": r"\b(chinh|can|giu|doi|dat|chuyen|dinh luong)\b",
}


class DialogueManager:
    def __init__(self, coordinator, classifier):
        self.coordinator = coordinator
        self.catalog = coordinator.catalog
        self.db = coordinator.db
        self.classifier = classifier

    @staticmethod
    def response(status, answer, **data):
        return {"status": status, "answer": answer, "sources": [], "topic": None, "tool_calls": [], **data}

    def reply(self, payload, legacy):
        user, query = payload["user_id"], payload["message"].strip()
        task_id = payload["task_id"]
        now = int(time.time())
        cid = payload.get("conversation_id")
        session = self.db.read_chat(cid, user, now) if cid else self.db.create_chat(user, now, SESSION_TTL)
        if not session:
            return self.response("conversation_unavailable", "Phiên không tồn tại hoặc đã hết hạn. Hãy mở cuộc trò chuyện mới.")
        cid, revision, state = session
        previous_state = state.copy()
        try:
            safety = self.coordinator.call("safety", "CHAT_CHECK", {"text": query}, task_id)
            if safety["answer"]:
                sources = [{"url": safety["source"], "title": "Hướng dẫn an toàn"}] if safety.get("source") else []
                result = self.response("safety", safety["answer"], sources=sources)
            else:
                result = self.route(payload, legacy, state, (cid, revision))
        except AgentError as exc:
            state = previous_state
            if exc.code in {"ALREADY_LOGGED", "STALE_PLAN", "PROFILE_MISSING", "MISSING_GPRE"}:
                result = self.response("needs_context", exc.message)
            else:
                result = self.response("unavailable", "Chưa hoàn tất được kiểm tra. Hãy thử lại với mâm đang xem.")
        if time.monotonic() >= payload["_deadline"]:
            return self.response("unavailable", "Yêu cầu đã quá thời gian kiểm tra. Hãy thử lại.")
        if state != previous_state and not self.db.save_chat(cid, user, revision, state, int(time.time()), SESSION_TTL):
            latest = self.db.read_chat(cid, user, int(time.time()))
            state = latest[2] if latest else {}
            result = self.response("conflict", "Phiên vừa thay đổi ở một yêu cầu khác. Hãy xem mâm mới rồi gửi lại.")
        return {**result, "conversation_id": cid, "plan_version": state.get("plan_version", 0),
                "report_id": state.get("report_id"), "referenced_food_id": state.get("referenced_food_id"),
                "pending_confirmation": state.get("pending_confirmation"), "confirmed_version": state.get("confirmed_version"),
                "plan": state.get("current", {}).get("options", [None])[0] if state.get("current") else None}

    def route(self, payload, legacy, state, session_key):
        user, query, task_id = (payload[k] for k in ("user_id", "message", "task_id"))
        q = folded(query)
        foods = mentions(query, self.catalog)
        prediction = self.classifier.predict(query) if self.classifier else None
        rule = explicit_intent(query, bool(foods))
        if rule == "MEAL_RECOMMENDATION" and state.get("current") and re.search(r"\b(ly do|vi sao|tai sao)\b", q):
            rule = "EXPLAIN_RECOMMENDATION"
        label = rule or (prediction[0] if prediction and prediction[2] else None)
        meta = {"intent": label, "intent_source": "rule" if rule else "model" if label else "clarify",
                "model_intent": prediction[0] if prediction else None,
                "confidence": round(prediction[1], 4) if prediction else None,
                "entities": [{"span": [m.start, m.end], "text": m.text, "ids": list(m.ids)} for m in foods]}
        if re.search(r"\b(gia ban|gia le|bao nhieu tien)\b", q) or (
                "nghien cuu" in q and re.search(r"\b(gia dinh|khong co so lieu|khong co du lieu)\b", q)):
            return self.response("no_evidence", "Mình chưa có dữ liệu để kiểm chứng yêu cầu này.",
                                 **{**meta, "intent": "OUT_OF_SCOPE", "intent_source": "rule"})
        if legacy._technical(query) or re.search(r"\b(do thi tri thuc|quan he trong kg)\b", q):
            return {**legacy._legacy_reply({**payload, "history": []}), **meta}
        report_id = payload.get("report_id")
        report = Report.model_validate(state["current"]) if state.get("current") else None
        version = state.get("plan_version", 0)
        supplied_version = payload.get("plan_version")
        if supplied_version is not None and supplied_version != version:
            return self.response("needs_context", "Phiên bản này đã cũ. Hãy kiểm tra mâm đang xem rồi gửi lại.", **meta)
        if report_id and (not report or report_id != report.report_id):
            rec = self.db.get_recommendation(report_id) if user else None
            index = payload.get("option_index") or 0
            if not rec or rec["user_id"] != user or rec["status"] not in {"OK", "WARNING"} or len(rec["options"]) <= index:
                return self.response("report_unavailable", "Không thể mở phương án của báo cáo này.", **meta)
            attached = Report.model_validate(rec["report"])
            attached.options = [attached.options[index]]
            report, error = self.coordinator.revise_chat_plan(attached, self.items(attached), task_id, payload.get("g_pre"))
            if error:
                return self.response("safety", error, **meta)
            self.commit(state, report, fresh=True)
            return self.describe(state, report, "Đã mở mâm từ báo cáo.", **meta)
        if LOG.search(q):
            if (not report or supplied_version != version or state.get("confirmed_version") != version
                    or re.search(r"\b(chua an|se an|dung ghi|khong ghi|neu)\b", q)):
                return self.response("needs_context", "Hãy chốt đúng phiên bản và nói rõ khi bạn đã ăn mâm đó.", **meta)
            checked, error = self.coordinator.revise_chat_plan(report, self.items(report), task_id, payload.get("g_pre"))
            if error:
                return self.response("safety", error, **meta)
            if time.monotonic() >= payload["_deadline"]:
                return self.response("unavailable", "Yêu cầu đã quá thời gian kiểm tra. Hãy thử lại.", **meta)
            meal = self.coordinator.log_meal(report.report_id, MealLogIn(
                adherence="OTHER", items=[{"food_id": fid, "grams": grams} for fid, grams in self.items(checked)]),
                chat_version=session_key)
            return self.response("logged", "Đã ghi nhận bữa bạn báo đã ăn.", meal_log_id=meal["meal_log_id"], **meta)
        if label != "CONFIRM_MEAL" and RESTORE.search(q):
            meta.update(intent="FOOD_COMPARISON", intent_source="rule")
            if not report or not state.get("previous"):
                return self.response("needs_context", "Phiên này chưa có mâm trước để quay lại.", **meta)
            previous = list(state["previous"])
            old = previous[0] if FIRST.search(q) else previous[-1]
            restored, error = self.coordinator.revise_chat_plan(
                report, self.items(Report.model_validate(old)), task_id, payload.get("g_pre"))
            if error:
                return self.response("safety", error, **meta)
            self.commit(state, restored, previous=[] if FIRST.search(q) else previous[:-1])
            return self.describe(state, restored, "Đã phục hồi và tính lại mâm trước.", **meta)
        if label == "CONFIRM_MEAL":
            if re.search(r"\b(khong|chua|dung chot|neu)\b", q) or not report or supplied_version != version:
                return self.response("needs_context", "Hãy xem mâm hiện tại và xác nhận đúng phiên bản.", **meta)
            if state.get("confirmed_version") == version:
                return self.response("confirmed", "Mâm này đã được chốt trong phiên.", **meta)
            if state.get("pending_confirmation") != version:
                return self.response("needs_context", "Mâm hiện tại chưa sẵn sàng để chốt.", **meta)
            checked, error = self.coordinator.revise_chat_plan(report, self.items(report), task_id, payload.get("g_pre"))
            if error:
                return self.response("safety", error, **meta)
            if checked.glucose != report.glucose or checked.options[0].prediction != report.options[0].prediction:
                self.commit(state, checked)
                return self.describe(state, checked, "Dữ liệu dự báo vừa thay đổi. Hãy xem lại mâm trước khi chốt.", **meta)
            state.update(confirmed_version=version, pending_confirmation=None, pending_action=None)
            return self.response("confirmed", "Đã chốt lựa chọn trong phiên. Bạn có thể ghi nhận riêng sau khi ăn.", **meta)
        pending = state.get("pending_action")
        if pending and (foods or AMOUNT.search(q)) and not rule and len(q.split()) <= 8:
            label = pending["intent"]
            meta.update(intent=label, intent_source="pending")
        if label in EDITS:
            if report is None:
                return self.response("needs_context", "Hãy mở hoặc yêu cầu gợi ý một mâm trước khi chỉnh món.", **meta)
            if not rule and meta["intent_source"] != "pending" and not re.search(EDIT_SIGNALS[label], q):
                return self.response("needs_context", "Bạn muốn chỉnh món hay chỉ xem thông tin về món đó?", **meta)
            if re.search(r"\b(?:khong (?:muon |can )?|dung |chua can )(?:thay|doi|them|bo|tang|giam|chinh)\b", q) or re.search(
                    r"\b(?:va|roi|dong thoi)\s+(?:bo|them|thay|doi|tang|giam|chinh)\b", q):
                return self.response("needs_context", "Bạn muốn thực hiện một thay đổi nào trước?", **meta)
            return self.edit(payload, state, report, label, foods, meta)
        if label == "MEAL_RECOMMENDATION" or (label == "GLUCOSE_PREDICTION" and report is None):
            predict = label == "GLUCOSE_PREDICTION"
            meal_type = next((meal for term, meal in MEALS.items() if term in q), None) or payload.get("meal_type")
            g_pre = payload.get("g_pre")
            if g_pre is None and user:
                recent = self.db.recent_glucose(user, limit=1)
                if recent and (datetime.now().astimezone() - datetime.fromisoformat(recent[0]["ts"])).total_seconds() <= 7200:
                    g_pre = recent[0]["value_mgdl"]
            if not (user and meal_type and g_pre):
                return self.response("needs_context", "Cần hồ sơ người dùng, loại bữa và đường huyết trước ăn để tạo gợi ý cá nhân.", **meta)
            report = self.coordinator.recommend(user, RecommendationRequest(
                meal_type=meal_type, g_pre=g_pre, question=query), persist=not predict, polish_report=False, offline=True)
            if report.status in {"BLOCKED", "NEED_CONFIRMATION"}:
                return self.response("safety", " ".join(n.message for n in report.safety_notices), **meta)
            if not report.options:
                return self.response("no_evidence", "Không tìm được mâm phù hợp với hồ sơ và giới hạn hiện tại.", **meta)
            if predict:
                return self.prediction(report, **meta)
            report.options = report.options[:1]
            self.commit(state, report, fresh=True)
            return self.describe(state, report, "Gợi ý mâm ăn.", **meta)
        if label == "GLUCOSE_PREDICTION" and report:
            return self.prediction(self.referred_report(q, state, report), **meta)
        if label == "EXPLAIN_RECOMMENDATION" and report:
            focus = self.referred_report(q, state, report)
            explanation = focus.options[0].explanation
            return self.response("answered", focus.narrative, evidence=[e.model_dump() for e in explanation.evidence],
                                 kg_paths=[path.model_dump() for path in explanation.kg_paths], **meta)
        if label in {"FOOD_COMPARISON", "NUTRITION_QUERY"}:
            return self.nutrition(state, report, label, query, foods, meta)
        if label == "GREETING":
            return self.response("greeting", "Chào bạn. Bạn có thể hỏi về dinh dưỡng hoặc gợi ý và chỉnh mâm ăn.", **meta)
        if label == "OUT_OF_SCOPE" and not rule:
            data = legacy.health_chat.reply(query)
            if data["status"] != "answered":
                return self.response("no_evidence", "Mình hỗ trợ câu hỏi dinh dưỡng, đường huyết và chỉnh mâm ăn.", **meta)
        if label == "HEALTH_KNOWLEDGE" or label is None or label == "OUT_OF_SCOPE":
            result = legacy.health_chat.reply(query)
            if result["status"] == "answered":
                return {**result, "tool_calls": ["search_health_knowledge"], **meta}
            return {**result, "tool_calls": [], **meta}
        return self.response("needs_context", "Bạn đang hỏi về mâm nào hoặc muốn biết thông tin gì?", **meta)

    def edit(self, payload, state, report, label, foods, meta):
        query, task_id = payload["message"], payload["task_id"]
        q = folded(query)
        items = dict(self.items(report))
        detail = {"intent": label}
        pending = state.get("pending_action") or {}
        continuation = meta["intent_source"] == "pending"
        if label == "FOOD_SUBSTITUTION" and (
                len(foods) > 2 or (len(foods) == 2
                                   and re.search(r"\b(hoac|hay)\b", q[foods[0].end:foods[1].start]))):
            state["pending_action"] = detail
            return self.response("needs_context", "Bạn muốn chọn món nào để thay? Hãy chọn một món trong danh mục.", **meta)
        implicit = label != "FOOD_ADDITION" and bool(REFERENCE.search(q) or IMPLICIT_EDIT.search(q))
        old = self.target(q, foods[:1] if label == "FOOD_SUBSTITUTION" and len(foods) > 1 else
                          [] if label in {"FOOD_ADDITION", "FOOD_SUBSTITUTION"} else foods, items, state,
                          implicit=implicit)
        if continuation and not foods and pending.get("target") in items:
            old = pending["target"]
        if label in {"FOOD_ADDITION", "FOOD_SUBSTITUTION"}:
            replacement = foods[-1:] if label == "FOOD_SUBSTITUTION" else foods
            choices = set(replacement[0].ids) - set(items) if len(replacement) == 1 else set()
            if continuation and not replacement and pending.get("food_id"):
                choices = {pending["food_id"]}
            if len(choices) != 1 or (label == "FOOD_SUBSTITUTION" and old is None):
                state["pending_action"] = detail
                return self.response("needs_context", "Bạn muốn thêm món nào, hoặc muốn thay món nào bằng món nào trong danh mục?", **meta)
            fid = next(iter(choices))
            if label == "FOOD_SUBSTITUTION":
                old_food = self.catalog.get(old)
                if self.catalog.get(fid)["group"] != old_food["group"]:
                    return self.response("needs_context", "Hãy chọn món mới cùng nhóm với món cần thay.", **meta)
                del items[old]
        else:
            if old is None:
                state["pending_action"] = detail
                return self.response("needs_context", "Bạn muốn chỉnh món nào trong mâm đang xem?", **meta)
            fid = old
        meta["resolved_food_id"] = fid
        if label == "FOOD_REMOVAL":
            del items[fid]
        else:
            food = self.catalog.get(fid)
            grams = resolve_amount(query, food, items.get(fid), label)
            meta["resolved_grams"] = grams
            current = items.get(fid)
            wrong_direction = ((label == "PORTION_INCREASE" and grams is not None and current is not None and grams <= current)
                               or (label == "PORTION_DECREASE" and grams is not None and current is not None and grams >= current))
            if grams not in food["portions"] or wrong_direction:
                state["pending_action"] = {**detail, "target": old, "food_id": fid}
                options = [g for g in food["portions"] if current is None or
                           (g > current if label == "PORTION_INCREASE" else g < current if label == "PORTION_DECREASE" else True)]
                choices = ", ".join(f"{g:g} g" for g in sorted(options))
                allowed = (f"Bạn có thể chọn {choices}." if choices
                           else "Danh mục chưa có mức khác theo hướng bạn yêu cầu.")
                return self.response("needs_context", f"{food['name']} chưa có khẩu phần phù hợp với cách bạn vừa nói. {allowed}", **meta)
            items[fid] = grams
        updated, error = self.coordinator.revise_chat_plan(report, list(items.items()), task_id, payload.get("g_pre"))
        if error:
            return self.response("safety", error, **meta)
        focus = None if label == "FOOD_REMOVAL" else fid
        self.commit(state, updated, focus=focus)
        return self.describe(state, updated, "Đã tính lại phương án.", **meta)

    @staticmethod
    def items(report):
        return [(it.food_id, it.grams) for it in report.options[0].candidate.items]

    def target(self, q, foods, items, state, implicit):
        if foods:
            ids = {fid for mention in foods for fid in mention.ids if fid in items}
            return next(iter(ids)) if len(ids) == 1 else None
        roles = {role for term, role in ROLE.items() if re.search(r"\b" + term + r"\b", q)}
        if roles:
            ids = [fid for fid in items if self.catalog.get(fid)["group"] in roles]
            return ids[0] if len(ids) == 1 else None
        focus = state.get("referenced_food_id")
        if implicit and focus in items:
            return focus
        return next(iter(items)) if implicit and len(items) == 1 else None

    @staticmethod
    def commit(state, report, fresh=False, previous=None, focus=None):
        version = state.get("plan_version", 0) + 1
        history = [] if fresh else (previous if previous is not None else [*state.get("previous", []), state["current"]])
        if len(history) > MAX_VERSIONS:
            history = history[:1] + history[-(MAX_VERSIONS - 1):]
        serialized = report.model_dump(mode="json")
        state.update(report_id=report.report_id, plan_version=version, current=serialized, previous=history,
                     original=serialized if fresh else state["original"], referenced_food_id=focus,
                     pending_action=None, pending_confirmation=version, confirmed_version=None)

    @staticmethod
    def referred_report(q, state, current):
        if FIRST.search(q) and state.get("original"):
            return Report.model_validate(state["original"])
        if PREVIOUS.search(q) and state.get("previous"):
            return Report.model_validate(state["previous"][-1])
        return current

    def describe(self, state, report, intro, **meta):
        option = report.options[0]
        items = ", ".join(f"{item.name} ({item.grams:g} g)" for item in option.candidate.items)
        totals = option.candidate.totals
        g = option.prediction
        notes = " ".join(n.message for n in report.safety_notices)
        return self.response("answered", f"{intro} {items}. Tổng {totals.kcal:g} kcal, "
                             f"{totals.carb_g:g} g carb, {totals.protein_g:g} g đạm, {totals.fiber_g:g} g xơ, "
                             f"{totals.fat_g:g} g béo. Dự báo sau ăn {g.g_post_mean:g} mg/dL ({g.model_version}). "
                             + (notes or "Số liệu là ước tính nghiên cứu."),
                             tool_calls=["recommend_meal" if not state["previous"] else "revise_meal"],
                             evidence=[e.model_dump() for e in option.explanation.evidence], **meta)

    def prediction(self, report, **meta):
        g = report.options[0].prediction
        return self.response("answered", f"Dự báo của mâm tham chiếu sau ăn là {g.g_post_mean:g} mg/dL "
                             f"({g.model_version}, độ tin cậy {g.confidence}). Đây là ước tính nghiên cứu.",
                             tool_calls=["predict_glucose"], prediction=g.model_dump(), **meta)

    def nutrition(self, state, report, label, query, foods, meta):
        q = folded(query)
        ids = [entry.ids[0] for entry in foods if len(entry.ids) == 1]
        selected = next((field for term, field in NUTRIENTS.items() if re.search(r"\b" + term + r"\b", q)), "kcal")
        if label == "FOOD_COMPARISON" and len(ids) == 2 and len(foods) == 2 and len(set(ids)) == 2:
            results = [(self.catalog.get(fid), item_nutrition(self.catalog.get(fid), 100)) for fid in ids]
            if selected == "gl":
                return self.response("no_evidence", "Catalog chưa có GI đã xác minh cho phép so sánh GL từng món.", **meta)
            return self.response("answered", "Ước tính từ catalog cho 100 g mỗi món. " + "; ".join(
                f"{food['name']} có {n[selected]:g} {'kcal' if selected == 'kcal' else 'g'}"
                for food, n in results) + ".", **meta)
        if label == "FOOD_COMPARISON" and not foods and report and state.get("previous"):
            old = state["previous"][-1] if PREVIOUS.search(q) else state["original"]
            first = Report.model_validate(old).options[0].candidate.totals
            current = report.options[0].candidate.totals
            return self.response("answered", f"Mâm tham chiếu có {first.kcal:g} kcal và {first.carb_g:g} g carb. "
                                 f"Mâm hiện tại có {current.kcal:g} kcal và {current.carb_g:g} g carb. "
                                 f"Chênh lệch {current.kcal - first.kcal:+.1f} kcal.", **meta)
        if label == "NUTRITION_QUERY":
            if len(ids) == 1 and len(foods) == 1:
                food = self.catalog.get(ids[0])
                if re.search(r"\bgi\b", q):
                    gi = verified_gi(food)
                    return self.response("answered" if gi is not None else "no_evidence",
                                         f"GI của {food['name']} là {gi:g}." if gi is not None else
                                         f"Catalog chưa có GI đã xác minh cho {food['name']}.", **meta)
                amount = resolve_amount(query, food, None, "NUTRITION_QUERY") if AMOUNT.search(q) else 100
                if amount is None or not 0 < amount <= 1500:
                    return self.response("needs_context", "Bạn muốn tính trên bao nhiêu gram thực phẩm?", **meta)
                values = item_nutrition(food, amount)
                if report and ids[0] in dict(self.items(report)):
                    state["referenced_food_id"] = ids[0]
                return self.response("answered", f"{food['name']} ({amount:g} g) ước tính "
                                     f"{values['kcal']:g} kcal, {values['carb_g']:g} g carb, "
                                     f"{values['protein_g']:g} g đạm, {values['fiber_g']:g} g xơ, "
                                     f"{values['fat_g']:g} g béo theo catalog.", **meta)
            if not foods and report:
                totals = self.referred_report(q, state, report).options[0].candidate.totals
                return self.response("answered", f"Mâm tham chiếu có {totals.kcal:g} kcal, {totals.carb_g:g} g carb, "
                                     f"{totals.protein_g:g} g đạm, {totals.fiber_g:g} g xơ và {totals.fat_g:g} g béo.", **meta)
        return self.response("needs_context", "Bạn muốn tra hoặc so sánh món hay phiên bản mâm nào?", **meta)
