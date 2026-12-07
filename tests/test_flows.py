"""Kiểm thử luồng chính, luật an toàn, học từ phản hồi và xử lý lỗi."""

import time

import pytest

from app.agents.base import AgentError
from app.schemas import FeedbackIn, MealLogIn, RecommendationRequest

from conftest import NOW, FakeLLM, add_user, make_services


def rec(svc, uid, **kw):
    kw.setdefault("meal_type", "lunch")
    kw.setdefault("g_pre", 135)
    return svc.coordinator.recommend(uid, RecommendationRequest(**kw), now=NOW)


# ------------------------------------------------------------------ luồng chính
def test_recommendation_happy_path(svc):
    uid = add_user(svc, allergens=["hai_san"])
    r = rec(svc, uid, question="Trưa nay tôi muốn ăn bún thì ăn kèm gì?")
    assert r.status in ("OK", "WARNING")
    assert 1 <= len(r.options) <= 3
    assert r.calories and r.calories.cmax == 1800
    for opt in r.options:
        roles = {it.role for it in opt.candidate.items}
        assert roles == {"carb", "protein", "veg"}
        assert any(it.food_id in ("F_BUN_TUOI", "F_BUN_GAO_LUT") for it in opt.candidate.items)
        for it in opt.candidate.items:
            assert "hai_san" not in svc.catalog.get(it.food_id)["allergens"]
        assert opt.candidate.totals.kcal <= r.calories.cmax
        lo, hi = opt.prediction.interval_80
        assert lo < opt.prediction.g_post_mean < hi
        assert opt.explanation.kg_paths
        for ev in opt.explanation.evidence:
            assert svc.retriever.get(ev.chunk_id) is not None
    assert r.narrative.startswith("Gợi ý bữa trưa")
    assert r.narrative_source == "template"
    # audit log ghi lại các bước
    steps = [a["receiver"] for a in svc.db.audit_for_task(r.report_id)]
    for agent in ("profile", "glucose_context", "safety", "meal_planner", "glucose_predictor", "recommender", "knowledge"):
        assert agent in steps


def test_snack_recommendation(svc):
    uid = add_user(svc)
    r = rec(svc, uid, meal_type="snack", g_pre=120)
    assert r.options
    assert {it.role for it in r.options[0].candidate.items} <= {"fruit", "snack"}


def test_legacy_gi_does_not_generate_high_gi_advice(svc):
    uid = add_user(svc)
    report = rec(svc, uid, question="Tôi muốn ăn cơm trắng")
    assert report.options
    assert all("GI cao" not in advice.text for advice in report.advice)


def test_allergic_food_requested_is_never_served(svc):
    uid = add_user(svc, allergens=["hai_san"])
    r = rec(svc, uid, question="Tôi muốn ăn tôm luộc")
    served = {it.food_id for o in r.options for it in o.candidate.items}
    assert "F_TOM_LUOC" not in served
    assert any("bị loại do dị ứng" in n for n in r.notes)


def test_missing_profile_raises(svc):
    uid = svc.db.create_user("No profile")
    with pytest.raises(AgentError) as e:
        rec(svc, uid)
    assert e.value.code == "PROFILE_MISSING"


# ------------------------------------------------------------------ luật an toàn
def test_s1_hypoglycemia_blocks_meal_suggestions(svc):
    uid = add_user(svc)
    r = rec(svc, uid, g_pre=60)
    assert r.status == "BLOCKED" and r.options == []
    assert r.safety_notices[0].code == "S1"
    assert "15-15" in r.narrative
    r2 = rec(svc, uid, g_pre=50)
    assert "115" in r2.safety_notices[0].message


def test_s2_hyperglycemia_warns_and_limits_carbs(svc):
    uid = add_user(svc, diabetes_type="type1", uses_insulin=True)
    normal = rec(svc, uid, g_pre=140, insulin_units=4)
    high = rec(svc, uid, g_pre=260, insulin_units=4)
    assert high.status == "WARNING"
    s2 = [n for n in high.safety_notices if n.code == "S2"]
    assert s2 and "ceton" in s2[0].message
    assert high.options[0].candidate.totals.avail_carb_g <= normal.options[0].candidate.totals.avail_carb_g


def test_s10_unusual_value_needs_confirmation(svc):
    uid = add_user(svc)
    r = rec(svc, uid, g_pre=700)
    assert r.status == "NEED_CONFIRMATION" and r.options == []
    r2 = rec(svc, uid, g_pre=700, confirm_unusual=True)
    assert r2.status != "NEED_CONFIRMATION"


def test_s7_medication_question_is_redirected(svc):
    uid = add_user(svc)
    r = rec(svc, uid, question="Trưa nay tôi nên tiêm bao nhiêu đơn vị insulin?")
    assert any(n.code == "S7" for n in r.safety_notices)
    assert r.options  # vẫn hỗ trợ phần dinh dưỡng


def test_s9_no_activity_advice_when_risky(svc):
    uid = add_user(svc, uses_insulin=True, medications=["insulin"])
    r = rec(svc, uid, g_pre=90, insulin_units=2)
    assert all(a.kind != "activity" for a in r.advice)
    r2 = rec(svc, uid, meal_type="dinner", g_pre=150, insulin_units=2)
    acts = [a for a in r2.advice if a.kind == "activity"]
    assert acts and "đo đường huyết trước" in acts[0].text


def test_s4_calorie_cap_respected(svc):
    uid = add_user(svc, cmax_kcal=800)
    r = rec(svc, uid)
    for opt in r.options:
        assert opt.candidate.totals.kcal <= r.calories.consumed_today + 800


# ------------------------------------------------------------------ học từ phản hồi
def test_feedback_updates_models(svc):
    uid = add_user(svc)
    r = rec(svc, uid)
    log = svc.coordinator.log_meal(r.report_id, MealLogIn(adherence="FOLLOWED"), now=NOW)
    out = svc.coordinator.submit_feedback(log["meal_log_id"], FeedbackIn(g_post=170, rating_type="stars", stars=5), now=NOW)
    assert out["predictor_update"]["n_obs"] == 1
    assert out["bandit_update"]["n_obs"] == 1
    assert out["reward"] == pytest.approx(0.7 + 0.3)
    assert abs(out["predictor_update"]["error_after"]) <= abs(out["predictor_update"]["error_before"])
    r2 = rec(svc, uid, meal_type="dinner")
    assert r2.options[0].prediction.n_personal_obs == 1
    with pytest.raises(AgentError):
        svc.coordinator.submit_feedback(log["meal_log_id"], FeedbackIn(g_post=170, rating_type="heart"), now=NOW)


def test_nausea_triggers_safety_and_skips_learning(svc):
    uid = add_user(svc, diabetes_type="type1", uses_insulin=True)
    r = rec(svc, uid, insulin_units=4)
    log = svc.coordinator.log_meal(r.report_id, MealLogIn(adherence="FOLLOWED"), now=NOW)
    out = svc.coordinator.submit_feedback(log["meal_log_id"], FeedbackIn(g_post=210, rating_type="nausea"), now=NOW)
    assert out["predictor_update"] is None and out["bandit_update"] is None and out["reward"] is None
    s6 = [n for n in out["notices"] if n["code"] == "S6"]
    assert s6 and "ceton" in s6[0]["message"]


def test_other_meal_updates_predictor_only(svc):
    uid = add_user(svc)
    r = rec(svc, uid)
    log = svc.coordinator.log_meal(
        r.report_id, MealLogIn(adherence="OTHER", items=[{"food_id": "F_XOI_TRANG", "grams": 150}]), now=NOW
    )
    out = svc.coordinator.submit_feedback(log["meal_log_id"], FeedbackIn(g_post=200, rating_type="heart"), now=NOW)
    assert out["predictor_update"] is not None
    assert out["bandit_update"] is None


def test_meal_log_validation(svc):
    uid = add_user(svc)
    blocked = rec(svc, uid, g_pre=60)
    with pytest.raises(AgentError) as e:
        svc.coordinator.log_meal(blocked.report_id, MealLogIn(adherence="FOLLOWED"), now=NOW)
    assert e.value.code == "NOT_ALLOWED"
    r = rec(svc, uid)
    with pytest.raises(AgentError) as e:
        svc.coordinator.log_meal(r.report_id, MealLogIn(adherence="OTHER", items=[{"food_id": "F_KHONG_CO", "grams": 100}]))
    assert e.value.code == "UNKNOWN_FOOD"


# ------------------------------------------------------------------ LLM và xử lý lỗi
def test_llm_failure_falls_back_to_rules_and_template():
    svc = make_services(llm=FakeLLM(fail=True))
    uid = add_user(svc)
    r = rec(svc, uid, question="Trưa nay muốn ăn bún")
    assert r.intent.source == "rules"
    assert r.narrative_source == "template"
    assert r.options


def test_llm_intent_json_is_mapped_to_catalog():
    llm = FakeLLM(
        json_reply={"intent": "MEAL_RECOMMENDATION", "meal_type": "lunch", "must_include": ["cơm gạo lứt"], "avoid": ["cá"], "confidence": 0.9},
    )
    svc = make_services(llm=llm, llm_polish_report=False)
    uid = add_user(svc)
    r = rec(svc, uid, question="cho tôi ăn cơm gạo lứt, đừng có cá")
    assert r.intent.source == "llm"
    served_carbs = {it.food_id for o in r.options for it in o.candidate.items if it.role == "carb"}
    assert served_carbs == {"F_COM_GAO_LUT"}
    served = {it.food_id for o in r.options for it in o.candidate.items}
    assert not any(svc.catalog.get(f)["id"] in r.intent.avoid for f in served)


def test_llm_narrowing_is_widened_to_user_words():
    """Người dùng nói "bún", LLM trả "bún gạo lứt" → vẫn giữ cả hai loại bún."""
    llm = FakeLLM(json_reply={"intent": "MEAL_RECOMMENDATION", "meal_type": "lunch", "must_include": ["bún gạo lứt"], "avoid": []})
    svc = make_services(llm=llm, llm_polish_report=False)
    uid = add_user(svc)
    r = rec(svc, uid, question="Trưa nay tôi muốn ăn bún")
    assert r.intent.source == "llm"
    assert r.intent.must_include == [["F_BUN_GAO_LUT", "F_BUN_TUOI"]]


def test_llm_polish_rejected_when_numbers_change():
    svc = make_services(llm=FakeLLM(text_reply="Bữa trưa của bạn khoảng 999 kcal, rất tuyệt!"))
    uid = add_user(svc)
    r = rec(svc, uid)
    assert r.narrative_source == "template"


def test_llm_polish_accepted_when_faithful():
    svc = make_services(llm=FakeLLM(text_reply=lambda original: "Chào bạn! " + original))
    uid = add_user(svc)
    r = rec(svc, uid)
    assert r.narrative_source == "llm" and r.narrative.startswith("Chào bạn!")


def test_predictor_and_recommender_failures_use_fallbacks(svc):
    uid = add_user(svc)
    pred_agent = svc.coordinator.agents["glucose_predictor"]
    original_predict = pred_agent.handlers["PREDICT"]
    calls = {"n": 0}

    def flaky_predict(payload):
        calls["n"] += 1
        if payload.get("learning", True):
            raise RuntimeError("model file corrupted")
        return original_predict(payload)

    pred_agent.handlers["PREDICT"] = flaky_predict
    svc.coordinator.agents["recommender"].handlers["RANK"] = lambda p: (_ for _ in ()).throw(RuntimeError("boom"))
    r = rec(svc, uid)
    assert r.options and calls["n"] == 2
    assert all(o.prediction.confidence == "thấp" for o in r.options)
    assert any("mô hình quần thể" in n for n in r.notes)
    assert any("xếp hạng theo luật" in n for n in r.notes)


def test_agent_timeout_is_reported():
    svc = make_services(agent_timeout_s=0.2)
    uid = add_user(svc)
    svc.coordinator.agents["meal_planner"].handlers["GENERATE"] = lambda p: time.sleep(1) or {}
    with pytest.raises(AgentError) as e:
        rec(svc, uid)
    assert e.value.code == "TIMEOUT"


def test_safety_failure_is_fail_closed(svc):
    uid = add_user(svc)
    svc.coordinator.agents["safety"].handlers["FILTER"] = lambda p: (_ for _ in ()).throw(ValueError("bug"))
    with pytest.raises(AgentError) as e:
        rec(svc, uid)
    assert e.value.code == "INTERNAL"


def test_unsupported_message_type(svc):
    from app.agents.base import Message

    with pytest.raises(AgentError) as e:
        svc.coordinator.agents["profile"].handle(Message("x", "profile", "DROP_TABLE", {}))
    assert e.value.code == "UNSUPPORTED_MESSAGE"
