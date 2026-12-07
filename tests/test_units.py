"""Kiểm thử đơn vị: dinh dưỡng, mô hình Bayes, phần thưởng, KG, RAG, hiểu câu hỏi."""

import numpy as np
import pytest

from app.agents.intent_agent import IntentAgent
from app.llm.client import NullLLM
from app.ml.bayes_linear import BayesLinearRegression
from app.ml.reward import glucose_score, reward, satisfaction_from_feedback
from app.config import RewardWeights
from app.nutrition import bmi, gi_category, item_nutrition, plan_totals, to_mgdl, walking_minutes_for


def test_nutrition_basics(svc):
    assert bmi(62, 160) == 24.2
    assert to_mgdl(7.5, "mmol/L") == pytest.approx(135.0)
    assert gi_category(55) == "low" and gi_category(60) == "medium" and gi_category(70) == "high"
    rice = svc.catalog.get("F_COM_GAO_LUT")
    n = item_nutrition(rice, 150)
    assert n["kcal"] == pytest.approx(168.0)
    assert n["gl"] == pytest.approx(68 * (23.5 - 1.8) * 1.5 / 100)
    totals = plan_totals([(rice, 150), (svc.catalog.get("F_UC_GA_LUOC"), 100)])
    assert totals["kcal"] == pytest.approx(333.0)
    assert walking_minutes_for(75, 62) == 25


def test_bayes_update_moves_toward_observation():
    m = BayesLinearRegression(np.zeros(2), np.ones(2) * 100, noise_sd=5)
    x = np.array([1.0, 2.0])
    before, sd_before = m.predict(x)
    for _ in range(5):
        m.update(x, 30.0)
    after, sd_after = m.predict(x)
    assert abs(after[0] - 30) < abs(before[0] - 30)
    assert sd_after[0] < sd_before[0]
    clone = BayesLinearRegression.from_state(m.to_state())
    assert np.allclose(clone.predict(x)[0], after)
    assert clone.n_obs == 5


def test_reward_and_satisfaction():
    w = RewardWeights()
    assert satisfaction_from_feedback("heart", None) == 1.0
    assert satisfaction_from_feedback("stars", 3) == 0.5
    assert satisfaction_from_feedback("abandoned", None) == 0.0
    assert satisfaction_from_feedback("nausea", None) is None
    assert glucose_score(150, 80, 180, 60) == 1.0
    assert glucose_score(210, 80, 180, 60) == pytest.approx(0.5)
    assert glucose_score(65, 80, 180, 60) == 0.0
    assert reward(150, 1.0, 80, 180, False, w) == pytest.approx(1.0)
    assert reward(150, 1.0, 80, 180, True, w) == pytest.approx(0.8)


def test_kg_paths_and_sources(svc):
    paths = svc.kg.explain_food("F_COM_GAO_LUT")
    assert paths and paths[0].nodes[0] == "Cơm gạo lứt"
    assert all(src in {c.doc_id for c in svc.retriever.chunks} for p in paths for src in p.sources)
    # Legacy GI values have no food-specific measurement reference, so the KG
    # must not claim a high-GI outcome for white rice.
    assert not [p for p in svc.kg.explain_food("F_COM_TRANG") if p.polarity == "caution"]


def test_rag_retrieves_relevant_note(svc):
    hits = svc.retriever.search("ăn rau trước tinh bột thứ tự ăn", k=1)
    assert hits and hits[0][0].doc_id == "note_food_order"
    hits = svc.retriever.search("hạ đường huyết quy tắc 15-15", k=1)
    assert hits[0][0].doc_id == "note_hypoglycemia"


@pytest.fixture
def intent(svc):
    return IntentAgent(NullLLM(), svc.catalog)


def test_intent_rules_want_bun(intent):
    out = intent.parse_intent({"question": "Bữa trưa nay tôi muốn ăn bún thì có món nào đi kèm để không vọt đường huyết không?"})
    it = out["intent"]
    assert it.source == "rules" and it.meal_type == "lunch"
    assert it.must_include == [["F_BUN_GAO_LUT", "F_BUN_TUOI"]]
    assert it.avoid == []


def test_intent_rules_negation_and_accentless(intent):
    it = intent.parse_intent({"question": "toi muon an com gao lut, khong an ca"})["intent"]
    assert ["F_COM_GAO_LUT"] in it.must_include
    assert "F_CA_HOI_AP_CHAO" in it.avoid and "F_CA_BASA_HAP" in it.avoid
    # câu có dấu: "cảm" không được nhận nhầm thành "cam"
    it2 = intent.parse_intent({"question": "Tôi cảm thấy đói, bữa tối nên ăn gì?"})["intent"]
    assert it2.must_include == [] and it2.meal_type == "dinner"


def test_intent_detects_medication_questions(intent):
    assert "insulin_dose" in intent.detect_medical("Tôi nên tiêm bao nhiêu đơn vị insulin trước bữa tối?")
    assert "medication" in intent.detect_medical("Có nên ngưng thuốc metformin không?")
    assert intent.detect_medical("Trưa nay ăn bún được không?") == []
