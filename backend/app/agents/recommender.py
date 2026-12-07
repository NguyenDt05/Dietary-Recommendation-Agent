"""Recommender Agent: contextual bandit (Thompson Sampling tuyến tính) trên tập mâm an toàn.

Điểm của một mâm = w_g · điểm đường huyết(Ĝpost) + w_s · mức hài lòng dự kiến − phạt.
- Mức hài lòng: hồi quy Bayes trên đặc trưng khẩu vị, prior lấy từ sở thích lúc onboarding.
- Khám phá: lấy mẫu trọng số khẩu vị và lấy mẫu Ĝpost từ phân phối dự báo (Thompson).
- Chỉ chọn trong tập đã qua lọc an toàn (Safety Agent), nên khám phá không đi ra ngoài vùng an toàn.
"""

from __future__ import annotations

import numpy as np

from ..catalog import FoodCatalog
from ..config import RewardWeights
from ..db import Database
from ..ml.bayes_linear import BayesLinearRegression
from ..ml.features import TASTE_NOISE_SD, TasteVocabulary
from ..ml.reward import glucose_score
from ..schemas import Candidate, Prediction, PreferencesIn, ProfileIn
from .base import Agent

LABELS = ["Đề xuất chính", "Lựa chọn quen thuộc", "Lựa chọn khác để đổi vị"]


class RecommenderAgent(Agent):
    name = "recommender"

    def __init__(
        self,
        db: Database,
        catalog: FoodCatalog,
        weights: RewardWeights,
        seed: int | None = None,
        explore_scale: float = 0.5,
    ):
        super().__init__()
        self.db = db
        self.catalog = catalog
        self.weights = weights
        self.vocab = TasteVocabulary([f["id"] for f in catalog.foods], catalog.cooking_codes, catalog.tag_codes)
        self.rng = np.random.default_rng(seed)
        self.explore_scale = explore_scale  # hệ số thu hẹp biên độ khám phá của Thompson Sampling
        self.handlers = {"RANK": self.rank, "UPDATE": self.update}

    # ------------------------------------------------------------ mô hình khẩu vị
    def _keys(self, user_id: int, scope: str) -> tuple[str, str]:
        return ("global", "taste_ts") if scope == "global" else (f"user:{user_id}", "taste_ts")

    def load(
        self, user_id: int, prefs: PreferencesIn | None, scope: str, learning: bool
    ) -> tuple[BayesLinearRegression, int]:
        if learning:
            stored = self.db.load_model_state(*self._keys(user_id, scope))
            if stored:
                state, version = stored
                return BayesLinearRegression.from_state(state), version
        prior_prefs = None if scope == "global" else (prefs.model_dump() if prefs else None)
        mu, var = self.vocab.prior(prior_prefs)
        return BayesLinearRegression(mu, var, TASTE_NOISE_SD), 0

    def phi_matrix(self, candidates: list[Candidate]) -> np.ndarray:
        return np.vstack([self.vocab.phi([it.model_dump() for it in c.items], self.catalog) for c in candidates])

    # ------------------------------------------------------------ xếp hạng
    def rank(self, payload: dict) -> dict:
        user_id: int = payload["user_id"]
        profile: ProfileIn = payload["profile"]
        prefs: PreferencesIn = payload["preferences"]
        candidates: list[Candidate] = payload["candidates"]
        preds: dict[str, Prediction] = payload["predictions"]
        explore: bool = payload.get("explore", True)
        policy: str = payload.get("policy", "learned")
        scope: str = payload.get("scope", "personal")
        learning: bool = payload.get("learning", True)
        meal_budget: float = payload.get("meal_budget", 0) or 1.0
        recent = payload.get("recent_foods", [])
        if not candidates:
            return {"ranked": [], "model_version": "none"}
        if policy == "rule":
            return self._rule_rank(candidates)

        model, version = self.load(user_id, prefs, scope, learning)
        Phi = self.phi_matrix(candidates)
        sat_mean, _ = model.predict(Phi, include_noise=False)
        g_mean = np.array([preds[c.candidate_id].g_post_mean for c in candidates])
        g_sd = np.array([preds[c.candidate_id].g_post_sd or 0.0 for c in candidates])

        if explore:
            theta = model.sample_weights(self.rng, scale=self.explore_scale)
            sat_sample = Phi @ theta
            g_sample = g_mean + self.explore_scale * g_sd * self.rng.standard_normal(len(candidates))
        else:
            sat_sample, g_sample = sat_mean, g_mean

        t_low, t_high = profile.target_low, profile.target_high
        w = self.weights
        # Phạt: vượt ngân sách calo của bữa, lặp món vừa ăn, dự báo trung bình sát ngưỡng trên (biên an toàn)
        penalty = np.array(
            [
                0.1 * max(0.0, (c.totals.kcal - meal_budget) / meal_budget)
                + 0.04 * sum(1 for it in c.items if it.food_id in recent)
                + 0.15 * min(1.0, max(0.0, (g - (t_high - 30.0)) / 30.0))
                for c, g in zip(candidates, g_mean)
            ]
        )

        def score(g: np.ndarray, s: np.ndarray) -> np.ndarray:
            gs = np.array([glucose_score(v, t_low, t_high, w.over_target_scale) for v in g])
            return w.w_glucose * gs + w.w_satisfaction * np.clip(s, 0.0, 1.0) - penalty

        sampled = score(g_sample, sat_sample)
        expected = score(g_mean, sat_mean)

        chosen: list[int] = [int(np.argmax(sampled))]
        food_sets = [frozenset(it.food_id for it in c.items) for c in candidates]

        order = np.argsort(-expected)
        for i in order:
            if food_sets[i] != food_sets[chosen[0]]:
                chosen.append(int(i))
                break
        top = [int(i) for i in order[:20] if int(i) not in chosen]
        if top:

            def distance(i: int) -> float:
                return min(1 - len(food_sets[i] & food_sets[j]) / len(food_sets[i] | food_sets[j]) for j in chosen)

            best = max(top, key=lambda i: (distance(i), expected[i]))
            if distance(best) > 0:
                chosen.append(best)

        ranked = [
            {
                "candidate_id": candidates[i].candidate_id,
                "label": LABELS[k],
                "score": round(float(expected[i]), 4),
                "satisfaction_estimate": round(float(np.clip(sat_mean[i], 0, 1)), 3),
            }
            for k, i in enumerate(chosen)
        ]
        return {"ranked": ranked, "model_version": f"TS-{scope}-v{version}", "explored": explore}

    @staticmethod
    def _rule_rank(candidates: list[Candidate]) -> dict:
        """Baseline theo luật: trong nhóm món hợp khẩu vị (≥ trung vị), chọn mâm GL thấp nhất. Không học."""
        tastes = sorted(c.prior_taste for c in candidates)
        median = tastes[len(tastes) // 2]
        pool = sorted([c for c in candidates if c.prior_taste >= median], key=lambda c: (c.totals.gl, -c.prior_taste))
        ranked, seen = [], set()
        for c in pool:
            key = frozenset(it.food_id for it in c.items)
            if key in seen:
                continue
            seen.add(key)
            ranked.append(
                {
                    "candidate_id": c.candidate_id,
                    "label": LABELS[len(ranked)],
                    "score": round(-c.totals.gl, 3),
                    "satisfaction_estimate": 0.5,
                }
            )
            if len(ranked) == 3:
                break
        return {"ranked": ranked, "model_version": "rule", "explored": False}

    # ------------------------------------------------------------ cập nhật
    def update(self, payload: dict) -> dict:
        user_id: int = payload["user_id"]
        prefs: PreferencesIn = payload["preferences"]
        items: list[dict] = payload["items"]
        satisfaction: float = payload["satisfaction"]
        scope: str = payload.get("scope", "personal")
        model, version = self.load(user_id, prefs, scope, learning=True)
        phi = self.vocab.phi(items, self.catalog)
        model.update(phi, satisfaction)
        self.db.save_model_state(*self._keys(user_id, scope), model.to_state(), version + 1)
        return {"version": version + 1, "n_obs": model.n_obs}
