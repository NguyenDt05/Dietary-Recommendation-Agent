"""Bộ mô phỏng người dùng ảo (DESIGN.md mục 13.2).

Mỗi người dùng ảo có tham số ẩn về đáp ứng đường huyết và khẩu vị. Hệ thống không biết các
tham số này và phải học dần qua phản hồi. Kết quả mô phỏng chỉ cho biết thuật toán có học được
trong các giả định đã đặt ra hay không, KHÔNG chứng minh hiệu quả lâm sàng.
"""

from __future__ import annotations

import math
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from app.agents.coordinator import CoordinatorConfig  # noqa: E402
from app.catalog import FoodCatalog  # noqa: E402
from app.config import DATA_DIR, Settings  # noqa: E402
from app.db import Database  # noqa: E402
from app.llm.client import NullLLM  # noqa: E402
from app.schemas import FeedbackIn, MealLogIn, PreferencesIn, ProfileIn, RecommendationRequest  # noqa: E402
from app.services import build_services  # noqa: E402

MEAL_TIMES = [("breakfast", 7, 0), ("lunch", 12, 0), ("dinner", 18, 30)]
SAMPLE_FOODS = [
    "F_COM_TRANG", "F_COM_GAO_LUT", "F_BUN_TUOI", "F_BANH_PHO", "F_KHOAI_LANG", "F_BANH_MI_TRANG",
    "F_UC_GA_LUOC", "F_THIT_LON_NAC_LUOC", "F_CA_BASA_HAP", "F_DAU_PHU_SOT_CA", "F_TRUNG_LUOC",
    "F_RAU_MUONG_LUOC", "F_SUP_LO_XANH", "F_CANH_BI_XANH",
]

POLICIES = {
    "Full": CoordinatorConfig(policy="learned", scope="personal", learning=True, enable_s5=True, explain=False, use_llm=False),
    "B-Rule": CoordinatorConfig(policy="rule", scope="personal", learning=False, enable_s5=True, explain=False, use_llm=False),
    "B-Pop": CoordinatorConfig(policy="learned", scope="global", learning=True, enable_s5=True, explain=False, use_llm=False),
    "B-NoSafe": CoordinatorConfig(policy="learned", scope="personal", learning=True, enable_s5=False, explain=False, use_llm=False),
}


def sigmoid(x: float) -> float:
    return 1.0 / (1.0 + math.exp(-x))


@dataclass
class VirtualUser:
    index: int
    profile: ProfileIn
    prefs: PreferencesIn
    beta_gl: float
    gamma_fiber: float
    delta_protein: float
    meal_offset: dict[str, float]
    noise_sd: float
    food_taste: dict[str, float]
    cook_taste: dict[str, float]
    gpre_seq: list[float] = field(default_factory=list)
    noise_seq: list[float] = field(default_factory=list)
    sat_noise_seq: list[float] = field(default_factory=list)

    def true_delta(self, totals: dict, meal_type: str, g_pre: float) -> float:
        return (
            5.0
            + self.beta_gl * totals["gl"]
            - self.gamma_fiber * totals["fiber_g"]
            - self.delta_protein * totals["protein_g"]
            - 0.2 * totals["fat_g"]
            + self.meal_offset[meal_type]
            - 0.25 * (g_pre - 120.0)
        )

    def true_satisfaction(self, items: list[dict], catalog: FoodCatalog) -> float:
        foods = [catalog.get(it["food_id"]) for it in items]
        z = np.mean([self.food_taste[f["id"]] + self.cook_taste[f["cooking"]] for f in foods]) + 0.3
        return sigmoid(float(z))


def make_users(n: int, n_meals: int, seed: int, catalog: FoodCatalog) -> list[VirtualUser]:
    rng = np.random.default_rng(seed)
    users = []
    for i in range(n):
        food_taste = {f["id"]: float(rng.normal(0, 1.0)) for f in catalog.foods}
        cook_taste = {c: float(rng.normal(0, 0.5)) for c in catalog.cooking_codes}
        sample_sorted = sorted(SAMPLE_FOODS, key=lambda fid: food_taste[fid])
        ratings = {fid: -1 for fid in sample_sorted[:2]} | {fid: 1 for fid in sample_sorted[-3:]}
        prefs = PreferencesIn(
            allergens=["hai_san"] if rng.random() < 0.25 else [],
            liked_foods=sample_sorted[-3:],
            ratings=ratings,
            preferred_cooking=[max(cook_taste, key=cook_taste.get)],
            cuisine_tags=["truyen_thong"] if rng.random() < 0.5 else [],
        )
        profile = ProfileIn(
            age=int(rng.integers(40, 71)),
            sex="female" if rng.random() < 0.5 else "male",
            weight_kg=round(float(rng.uniform(50, 85)), 1),
            height_cm=round(float(rng.uniform(150, 175)), 1),
            diabetes_type="type2",
            medications=["metformin"],
            cmax_kcal=int(rng.choice([1500, 1600, 1800, 2000])),
        )
        gpre_mean = float(rng.uniform(105, 150))
        u = VirtualUser(
            index=i,
            profile=profile,
            prefs=prefs,
            beta_gl=float(rng.uniform(1.2, 3.8)),
            gamma_fiber=float(rng.uniform(0.5, 2.0)),
            delta_protein=float(rng.uniform(0.1, 0.5)),
            meal_offset={"breakfast": float(rng.uniform(0, 20)), "lunch": 0.0, "dinner": float(rng.uniform(-5, 15)), "snack": 0.0},
            noise_sd=float(rng.uniform(10, 20)),
            food_taste=food_taste,
            cook_taste=cook_taste,
        )
        u.gpre_seq = [float(np.clip(rng.normal(gpre_mean, 15), 75, 230)) for _ in range(n_meals)]
        u.noise_seq = [float(rng.normal(0, 1)) for _ in range(n_meals)]
        u.sat_noise_seq = [float(rng.normal(0, 0.08)) for _ in range(n_meals)]
        users.append(u)
    return users


def run_policy(name: str, cfg: CoordinatorConfig, users: list[VirtualUser], days: int, seed: int) -> dict:
    settings = Settings()
    settings.random_seed = seed
    svc = build_services(settings, config=cfg, db=Database(":memory:", audit=False), llm=NullLLM("mô phỏng"))
    co, db, catalog = svc.coordinator, svc.db, svc.catalog
    records = []
    violations = 0
    start = datetime(2026, 1, 5, tzinfo=datetime.now().astimezone().tzinfo)
    t0 = time.perf_counter()
    for u in users:
        uid = db.create_user(f"virtual-{u.index}")
        db.save_profile(uid, u.profile.model_dump())
        db.save_preferences(uid, u.prefs.model_dump())
        k = 0
        for d in range(days):
            for meal_type, hh, mm in MEAL_TIMES:
                now = start + timedelta(days=d, hours=hh, minutes=mm)
                g_pre = u.gpre_seq[k]
                report = co.recommend(uid, RecommendationRequest(meal_type=meal_type, g_pre=g_pre), now=now)
                if not report.options:
                    records.append({"user": u.index, "k": k, "served": False})
                    k += 1
                    continue
                opt = report.options[0]
                items = [it.model_dump() for it in opt.candidate.items]
                # kiểm tra độc lập ràng buộc cứng trên mâm được phục vụ
                if any(catalog.has_allergen(catalog.get(it["food_id"]), set(u.prefs.allergens)) for it in items):
                    violations += 1
                if report.calories and report.calories.remaining_after < -0.5:
                    violations += 1
                totals = opt.candidate.totals.model_dump()
                g_post = g_pre + u.true_delta(totals, meal_type, g_pre) + u.noise_sd * u.noise_seq[k]
                g_post = float(np.clip(g_post, 40, 450))
                true_sat = u.true_satisfaction(items, catalog)
                obs_sat = float(np.clip(true_sat + u.sat_noise_seq[k], 0, 1))
                stars = int(np.clip(round(1 + 4 * obs_sat), 1, 5))
                log = co.log_meal(report.report_id, MealLogIn(adherence="FOLLOWED"), now=now + timedelta(minutes=5))
                co.submit_feedback(
                    log["meal_log_id"],
                    FeedbackIn(g_post=g_post, rating_type="stars", stars=stars),
                    now=now + timedelta(hours=2),
                )
                t_low, t_high = u.profile.target_low, u.profile.target_high
                records.append(
                    {
                        "user": u.index,
                        "k": k,
                        "served": True,
                        "g_post": g_post,
                        "pred": opt.prediction.g_post_mean,
                        "in_range": t_low <= g_post <= t_high,
                        "above": g_post > t_high,
                        "sat": true_sat,
                        "kcal": totals["kcal"],
                        "gl": totals["gl"],
                    }
                )
                k += 1
    elapsed = time.perf_counter() - t0
    co.shutdown()
    return {"name": name, "records": records, "violations": violations, "elapsed_s": elapsed}


def summarize(result: dict, n_meals: int) -> dict:
    served = [r for r in result["records"] if r["served"]]
    if not served:
        return {"policy": result["name"], "served": 0}
    last_start = int(n_meals * 2 / 3)
    late = [r for r in served if r["k"] >= last_start]
    early_err = [abs(r["g_post"] - r["pred"]) for r in served if r["k"] < 10]
    late_err = [abs(r["g_post"] - r["pred"]) for r in late]
    return {
        "policy": result["name"],
        "served_rate": len(served) / len(result["records"]),
        "in_range": float(np.mean([r["in_range"] for r in served])),
        "in_range_late": float(np.mean([r["in_range"] for r in late])) if late else float("nan"),
        "above": float(np.mean([r["above"] for r in served])),
        "satisfaction": float(np.mean([r["sat"] for r in served])),
        "satisfaction_late": float(np.mean([r["sat"] for r in late])) if late else float("nan"),
        "mae_first10": float(np.mean(early_err)) if early_err else float("nan"),
        "mae_late": float(np.mean(late_err)) if late_err else float("nan"),
        "mean_gl": float(np.mean([r["gl"] for r in served])),
        "violations": result["violations"],
        "elapsed_s": result["elapsed_s"],
    }


def learning_curve(result: dict, n_meals: int, window: int = 6) -> list[dict]:
    rows = []
    served = [r for r in result["records"] if r["served"]]
    for k in range(n_meals):
        block = [r for r in served if k - window < r["k"] <= k]
        if not block:
            continue
        rows.append(
            {
                "policy": result["name"],
                "meal_index": k,
                "mae": float(np.mean([abs(r["g_post"] - r["pred"]) for r in block])),
                "in_range": float(np.mean([r["in_range"] for r in block])),
                "satisfaction": float(np.mean([r["sat"] for r in block])),
            }
        )
    return rows


def load_catalog() -> FoodCatalog:
    return FoodCatalog(DATA_DIR / "foods.json")
