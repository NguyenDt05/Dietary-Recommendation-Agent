"""Glucose Predictor Agent (M0): hồi quy Bayes dự báo đường huyết 2 giờ sau ăn.

- Khởi đầu từ prior quần thể theo loại tiểu đường (khởi đầu lạnh).
- Sau mỗi bữa có Gpost, cập nhật posterior của riêng người dùng (scope "user:<id>")
  hoặc của mô hình chung (scope "global", dùng cho baseline không cá nhân hoá).
- Trả về trung bình, độ lệch chuẩn và khoảng 80% cho từng mâm ứng viên.
"""

from __future__ import annotations

import numpy as np
import math
from typing import TYPE_CHECKING

from ..db import Database
from ..ml.bayes_linear import BayesLinearRegression
from ..ml.features import predictor_prior, predictor_x
from ..schemas import Candidate, Prediction, ProfileIn
from .base import Agent

if TYPE_CHECKING:
    from ..deep_learning.mlp import DeepLearningPredictor

Z80 = 1.2816  # phân vị 90% của phân phối chuẩn → khoảng 80% hai phía


class GlucosePredictorAgent(Agent):
    name = "glucose_predictor"

    def __init__(self, db: Database, deep_predictor: DeepLearningPredictor | None = None,
                 prediction_model: str = "bayesian"):
        super().__init__()
        self.db = db
        self.deep_predictor = deep_predictor
        self.prediction_model = prediction_model
        self.handlers = {"PREDICT": self.predict, "UPDATE": self.update}

    # ------------------------------------------------------------ trạng thái mô hình
    @staticmethod
    def _keys(user_id: int, profile: ProfileIn, scope: str) -> tuple[str, str]:
        if scope == "global":
            return "global", f"predictor_m0:{profile.diabetes_type}"
        return f"user:{user_id}", "predictor_m0"

    def load(self, user_id: int, profile: ProfileIn, scope: str, learning: bool) -> tuple[BayesLinearRegression, int]:
        if learning:
            stored = self.db.load_model_state(*self._keys(user_id, profile, scope))
            if stored:
                state, version = stored
                return BayesLinearRegression.from_state(state), version
        mu, var, noise = predictor_prior(profile.diabetes_type)
        return BayesLinearRegression(mu, var, noise), 0


    # Agent chọn MLP và gọi dự báo cho từng bữa ứng viên
    def predict(self, payload: dict) -> dict:
        if self.prediction_model == "mlp":
            if self.deep_predictor is None:
                self._audit_fallback(payload, "MODEL_UNAVAILABLE")
            else:
                try:
                    return self._predict_mlp(payload)
                except (ValueError, TypeError, KeyError, OverflowError, RuntimeError) as exc:
                    self._audit_fallback(payload, type(exc).__name__)
        return self._predict_bayesian(payload)

    def _audit_fallback(self, payload: dict, reason: str) -> None:
        self.db.audit(payload.get("task_id", "prediction"), self.name, self.name,
                      "M1_FALLBACK_M0", False, 0, reason)

    def _predict_mlp(self, payload: dict) -> dict:
        candidates: list[Candidate] = payload["candidates"]
        profile: ProfileIn = payload["profile"]
        g_pre = payload["g_pre"]
        meal_type = payload["meal_type"]
        predictions: dict[str, Prediction] = {}
        features: dict[str, list[float]] = {}
        for candidate in candidates:
            totals = candidate.totals
            mean = self.deep_predictor.predict(
                glucose_pre_mg_dl=g_pre, meal_type=meal_type,
                calories_kcal=totals.kcal, carbs_g=totals.carb_g,
                protein_g=totals.protein_g, fat_g=totals.fat_g, fiber_g=totals.fiber_g,
            )
            if not math.isfinite(mean):
                raise ValueError("M1 returned a non-finite prediction")
            low, high = profile.target_low, profile.target_high
            status = "BELOW_RANGE" if mean < low else "IN_RANGE" if mean <= high else "ABOVE_RANGE"
            predictions[candidate.candidate_id] = Prediction(
                g_pre=round(g_pre, 1), g_post_mean=round(mean, 1),
                target=(low, high), status=status, model_version="M1-MLP",
                confidence="thấp", n_personal_obs=0,
            )
            # Feedback continues updating M0 so it remains a live fallback.
            features[candidate.candidate_id] = [float(v) for v in predictor_x(
                totals.model_dump(), meal_type, g_pre, payload.get("insulin_units"))]
        return {"predictions": predictions, "model_version": "M1-MLP", "features": features}

    def _predict_bayesian(self, payload: dict) -> dict:
        user_id: int = payload["user_id"]
        profile: ProfileIn = payload["profile"]
        candidates: list[Candidate] = payload["candidates"]
        g_pre: float = payload["g_pre"]
        meal_type: str = payload["meal_type"]
        insulin: float | None = payload.get("insulin_units")
        scope: str = payload.get("scope", "personal")
        learning: bool = payload.get("learning", True)
        if not candidates:
            return {"predictions": {}, "model_version": "M0-v0", "features": {}}

        model, version = self.load(user_id, profile, scope, learning)
        X = np.vstack([predictor_x(c.totals.model_dump(), meal_type, g_pre, insulin) for c in candidates])
        delta, sd = model.predict(X)

        # Típ 1 / dùng insulin mà không ghi nhận liều → dự báo kém tin cậy, nới rộng khoảng
        insulin_missing = (profile.diabetes_type == "type1" or profile.uses_insulin) and insulin is None
        if insulin_missing:
            sd = sd * 1.5

        t_low, t_high = profile.target_low, profile.target_high
        preds: dict[str, Prediction] = {}
        feats: dict[str, list[float]] = {}
        for c, d, s, x in zip(candidates, delta, sd, X):
            mean = float(g_pre + d)
            lo, hi = mean - Z80 * s, mean + Z80 * s
            if mean < t_low:
                status = "BELOW_RANGE"
            elif hi <= t_high:
                status = "IN_RANGE"
            elif mean <= t_high:
                status = "NEAR_LIMIT"
            else:
                status = "ABOVE_RANGE"
            if insulin_missing or s >= 30:
                conf = "thấp"
            elif s >= 22:
                conf = "trung bình"
            else:
                conf = "cao"
            preds[c.candidate_id] = Prediction(
                g_pre=round(g_pre, 1),
                g_post_mean=round(mean, 1),
                g_post_sd=round(float(s), 1),
                interval_80=(round(lo, 1), round(hi, 1)),
                target=(t_low, t_high),
                status=status,
                model_version=f"M0-{scope}-v{version}",
                confidence=conf,
                n_personal_obs=model.n_obs,
            )
            feats[c.candidate_id] = [float(v) for v in x]
        return {"predictions": preds, "model_version": f"M0-{scope}-v{version}", "features": feats}

    # ------------------------------------------------------------ cập nhật
    def update(self, payload: dict) -> dict:
        user_id: int = payload["user_id"]
        profile: ProfileIn = payload["profile"]
        x = np.asarray(payload["features"], dtype=float)
        delta_observed: float = payload["delta"]
        scope: str = payload.get("scope", "personal")
        model, version = self.load(user_id, profile, scope, learning=True)
        before, _ = model.predict(x.reshape(1, -1))
        model.update(x, delta_observed)
        after, _ = model.predict(x.reshape(1, -1))
        self.db.save_model_state(*self._keys(user_id, profile, scope), model.to_state(), version + 1)
        return {
            "version": version + 1,
            "n_obs": model.n_obs,
            "error_before": round(float(delta_observed - before[0]), 1),
            "error_after": round(float(delta_observed - after[0]), 1),
        }
