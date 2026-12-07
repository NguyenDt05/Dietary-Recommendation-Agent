"""Coordinator -> Prediction Agent -> real M1 artifact, with M0 fallback."""

import pytest

pytest.importorskip("torch")

from app.deep_learning import mlp
from app.schemas import RecommendationRequest

from conftest import NOW, add_user, make_services


def test_m1_loaded_once_and_used_by_coordinator(monkeypatch):
    loads = 0
    original = mlp.DeepLearningPredictor

    class CountedPredictor(original):
        def __init__(self):
            nonlocal loads
            loads += 1
            super().__init__()

    monkeypatch.setattr(mlp, "DeepLearningPredictor", CountedPredictor)
    svc = make_services(prediction_model="mlp")
    try:
        uid = add_user(svc)
        for _ in range(2):
            report = svc.coordinator.recommend(uid, RecommendationRequest(meal_type="lunch", g_pre=135), now=NOW)
            assert report.options
            for option in report.options:
                prediction = option.prediction
                assert prediction.model_version == "M1-MLP"
                assert prediction.g_post_sd is None
                assert prediction.interval_80 is None
            assert any(a["receiver"] == "glucose_predictor" and a["type"] == "PREDICT"
                       for a in svc.db.audit_for_task(report.report_id))
        assert loads == 1
    finally:
        svc.coordinator.shutdown()


def test_missing_m1_uses_audited_m0_fallback(monkeypatch):
    class MissingPredictor:
        def __init__(self):
            raise FileNotFoundError("missing model")

    monkeypatch.setattr(mlp, "DeepLearningPredictor", MissingPredictor)
    svc = make_services(prediction_model="mlp")
    try:
        uid = add_user(svc)
        report = svc.coordinator.recommend(uid, RecommendationRequest(meal_type="lunch", g_pre=135), now=NOW)
        assert report.options
        assert report.options[0].prediction.model_version.startswith("M0-")
        assert any(a["type"] == "LOAD_M1" and not a["ok"] for a in svc.db.audit_for_task("startup"))
        assert any(a["type"] == "M1_FALLBACK_M0" and not a["ok"]
                   for a in svc.db.audit_for_task(report.report_id))
    finally:
        svc.coordinator.shutdown()


def test_m1_invalid_input_falls_back_and_audits():
    svc = make_services(prediction_model="mlp")
    try:
        uid = add_user(svc)
        report = svc.coordinator.recommend(uid, RecommendationRequest(meal_type="lunch", g_pre=450), now=NOW)
        assert report.options
        assert report.options[0].prediction.model_version.startswith("M0-")
        assert any(a["type"] == "M1_FALLBACK_M0" for a in svc.db.audit_for_task(report.report_id))
    finally:
        svc.coordinator.shutdown()
