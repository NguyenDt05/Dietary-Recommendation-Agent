"""Đặc trưng cho mô hình dự báo đường huyết và mô hình khẩu vị."""

from __future__ import annotations

import numpy as np

# ---------------------------------------------------------------- dự báo đường huyết (M0)
PRED_FEATURES = [
    "bias",
    "gl_per10",  # tải đường huyết của mâm / 10
    "fiber_per5",  # chất xơ (g) / 5
    "protein_per10",  # đạm (g) / 10
    "fat_per10",  # béo (g) / 10
    "is_breakfast",
    "is_dinner",
    "gpre_centered",  # (Gpre - 120) / 50
    "insulin_per5",  # liều insulin đã ghi nhận / 5
]

# Prior quần thể cho Δ = Gpost - Gpre (mg/dL). Đây là giả định khởi đầu hợp lý để mô hình
# học tiếp từ dữ liệu cá nhân, KHÔNG phải tham số lâm sàng đã kiểm chứng.
_PRIOR_MEAN = {
    "type2": [8.0, 22.0, -6.0, -3.0, -2.0, 8.0, 5.0, -12.0, -20.0],
    "type1": [10.0, 30.0, -6.0, -3.0, -2.0, 10.0, 5.0, -10.0, -30.0],
    "prediabetes": [5.0, 15.0, -5.0, -3.0, -2.0, 5.0, 3.0, -15.0, 0.0],
}
_PRIOR_SD = {
    "type2": [15.0, 8.0, 4.0, 3.0, 3.0, 6.0, 6.0, 6.0, 15.0],
    "type1": [20.0, 12.0, 4.0, 3.0, 3.0, 8.0, 8.0, 8.0, 20.0],
    "prediabetes": [12.0, 6.0, 4.0, 3.0, 3.0, 5.0, 5.0, 6.0, 5.0],
}
NOISE_SD = {"type2": 20.0, "type1": 30.0, "prediabetes": 15.0}


def predictor_prior(diabetes_type: str) -> tuple[np.ndarray, np.ndarray, float]:
    key = diabetes_type if diabetes_type in _PRIOR_MEAN else "type2"
    mu = np.array(_PRIOR_MEAN[key])
    var = np.array(_PRIOR_SD[key]) ** 2
    return mu, var, NOISE_SD[key]


def predictor_x(totals: dict, meal_type: str, g_pre: float, insulin_units: float | None) -> np.ndarray:
    return np.array(
        [
            1.0,
            totals["gl"] / 10.0,
            totals["fiber_g"] / 5.0,
            totals["protein_g"] / 10.0,
            totals["fat_g"] / 10.0,
            1.0 if meal_type == "breakfast" else 0.0,
            1.0 if meal_type == "dinner" else 0.0,
            (g_pre - 120.0) / 50.0,
            (insulin_units or 0.0) / 5.0,
        ]
    )


# ---------------------------------------------------------------- mô hình khẩu vị (bandit)
class TasteVocabulary:
    """Từ vựng đặc trưng khẩu vị: bias + từng món + cách chế biến + nhãn ẩm thực."""

    def __init__(self, food_ids: list[str], cooking_codes: list[str], tag_codes: list[str]):
        self.names = ["bias"] + [f"food:{f}" for f in food_ids] + [f"cook:{c}" for c in cooking_codes] + [
            f"tag:{t}" for t in tag_codes
        ]
        self.index = {n: i for i, n in enumerate(self.names)}
        self.dim = len(self.names)

    def phi(self, items: list[dict], catalog) -> np.ndarray:
        """items: [{food_id, ...}]. Mỗi món đóng góp 1/n vào các đặc trưng của nó."""
        v = np.zeros(self.dim)
        v[0] = 1.0
        n = max(len(items), 1)
        for it in items:
            food = catalog.get(it["food_id"])
            if food is None:
                continue
            for key in (f"food:{food['id']}", f"cook:{food['cooking']}", *[f"tag:{t}" for t in food.get("tags", [])]):
                idx = self.index.get(key)
                if idx is not None:
                    v[idx] += 1.0 / n
        return v

    def prior(self, preferences: dict | None) -> tuple[np.ndarray, np.ndarray]:
        """Prior mức hài lòng (thang 0–1) từ khai báo sở thích lúc onboarding."""
        mu = np.zeros(self.dim)
        sd = np.zeros(self.dim)
        mu[0], sd[0] = 0.50, 0.10
        for name, i in self.index.items():
            if name.startswith("food:"):
                sd[i] = 0.35
            elif name.startswith("cook:") or name.startswith("tag:"):
                sd[i] = 0.15
        prefs = preferences or {}
        for fid in prefs.get("liked_foods", []):
            i = self.index.get(f"food:{fid}")
            if i is not None:
                mu[i] += 0.30
        for fid, r in prefs.get("ratings", {}).items():
            i = self.index.get(f"food:{fid}")
            if i is not None:
                mu[i] += 0.30 if r > 0 else (-0.45 if r < 0 else 0.0)
        for c in prefs.get("preferred_cooking", []):
            i = self.index.get(f"cook:{c}")
            if i is not None:
                mu[i] += 0.08
        for t in prefs.get("cuisine_tags", []):
            i = self.index.get(f"tag:{t}")
            if i is not None:
                mu[i] += 0.05
        return mu, sd**2


TASTE_NOISE_SD = 0.20
