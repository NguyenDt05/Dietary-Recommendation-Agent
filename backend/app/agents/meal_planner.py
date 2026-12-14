"""Meal Planner Agent: sinh tập mâm ứng viên thoả ràng buộc cứng (dị ứng, món không ăn, calo)."""

from __future__ import annotations

import hashlib
import itertools

from ..catalog import FoodCatalog
from ..config import MEAL_SHARES
from ..nutrition import gi_category, item_nutrition, plan_totals, verified_gi
from ..schemas import Candidate, MealIntent, PlanItem, PreferencesIn, ProfileIn, Totals
from .base import Agent

MAIN_ROLES = ("carb", "protein", "veg")
SNACK_ROLES = ("fruit", "snack")


class MealPlannerAgent(Agent):
    name = "meal_planner"

    def __init__(self, catalog: FoodCatalog, top_k: dict | None = None, max_candidates: int = 150):
        super().__init__()
        self.catalog = catalog
        self.top_k = top_k or {"carb": 6, "protein": 6, "veg": 5, "fruit": 5, "snack": 3}
        self.max_candidates = max_candidates
        self.handlers = {"GENERATE": self.generate, "BUILD_DRAFT": self.build_draft}

    # ------------------------------------------------------------ điểm khẩu vị sơ bộ
    @staticmethod
    def food_pref_score(food: dict, prefs: PreferencesIn, recent: set[str]) -> float:
        s = 0.0
        if food["id"] in prefs.liked_foods:
            s += 1.0
        s += float(prefs.ratings.get(food["id"], 0))
        if food["cooking"] in prefs.preferred_cooking:
            s += 0.5
        if set(food.get("tags", [])) & set(prefs.cuisine_tags):
            s += 0.3
        if food["group"] in ("carb", "fruit"):
            cat = gi_category(verified_gi(food))
            s += {"low": 0.3, "medium": 0.0, "high": -0.3}.get(cat or "", 0.0)
        if food["id"] in recent:
            s -= 0.3
        return s

    # ------------------------------------------------------------ sinh ứng viên
    def generate(self, payload: dict) -> dict:
        profile: ProfileIn = payload["profile"]
        prefs: PreferencesIn = payload["preferences"]
        intent: MealIntent = payload.get("intent") or MealIntent()
        meal_type: str = payload["meal_type"]
        remaining: float = payload["remaining_kcal"]
        recent = set(payload.get("recent_foods", []))
        low_carb_mode: bool = payload.get("low_carb_mode", False)

        diagnostics: dict = {"excluded_allergen": [], "excluded_user": [], "must_blocked": [], "notes": []}
        allergens = set(prefs.allergens)
        excluded = set(prefs.excluded_foods) | set(intent.avoid)

        def allowed(food: dict) -> bool:
            if self.catalog.has_allergen(food, allergens):
                diagnostics["excluded_allergen"].append(food["id"])
                return False
            if food["id"] in excluded:
                diagnostics["excluded_user"].append(food["id"])
                return False
            return True

        meal_budget = MEAL_SHARES[meal_type] * profile.cmax_kcal
        cap = min(remaining, 1.3 * meal_budget)
        roles = SNACK_ROLES if meal_type == "snack" else MAIN_ROLES

        pools: dict[str, list[dict]] = {}
        for role in roles:
            pool = [f for f in self.catalog.group(role) if allowed(f)]
            if low_carb_mode and role == "carb":
                pool = [f for f in pool if gi_category(verified_gi(f)) != "high"] or pool
            pool.sort(key=lambda f: -self.food_pref_score(f, prefs, recent))
            pools[role] = pool

        # Ràng buộc "muốn ăn" từ câu hỏi tự nhiên
        forced: dict[str, list[dict]] = {}
        for group in intent.must_include:
            foods = [self.catalog.get(fid) for fid in group if self.catalog.get(fid)]
            ok = [f for f in foods if f["group"] in roles and f["id"] in {x["id"] for x in pools[f["group"]]}]
            if not ok:
                diagnostics["must_blocked"].append([f["name"] for f in foods])
                continue
            role = ok[0]["group"]
            forced.setdefault(role, [])
            forced[role].extend(f for f in ok if f not in forced[role])

        selected: dict[str, list[dict]] = {}
        for role in roles:
            if role in forced:
                selected[role] = forced[role][: self.top_k[role]]
            else:
                selected[role] = pools[role][: self.top_k[role]]

        if cap < 60:
            diagnostics["notes"].append("Lượng calo còn lại trong ngày quá thấp để gợi ý thêm một bữa.")
            return {"candidates": [], "diagnostics": diagnostics, "meal_budget": round(meal_budget), "cap": round(cap)}

        if meal_type == "snack":
            combos = self._snack_combos(selected)
        else:
            combos = self._main_combos(selected, small_protein=False)

        candidates = self._build(combos, prefs, recent, cap, meal_budget)
        if not candidates and meal_type != "snack":
            candidates = self._build(self._main_combos(selected, small_protein=True), prefs, recent, cap, meal_budget)
            if candidates:
                diagnostics["notes"].append("Đã giảm khẩu phần để vừa lượng calo còn lại.")
        if payload.get("require_requested"):
            required = [set(group) for group in intent.must_include]
            candidates = [c for c in candidates if all(group & {i.food_id for i in c.items} for group in required)]
        if not candidates:
            diagnostics["notes"].append("Không có tổ hợp nào vừa với lượng calo còn lại.")

        candidates.sort(key=lambda c: -(c.prior_taste - 0.002 * abs(c.totals.kcal - meal_budget)))
        for key in ("excluded_allergen", "excluded_user"):
            diagnostics[key] = sorted(set(diagnostics[key]))
        return {
            "candidates": candidates[: self.max_candidates],
            "diagnostics": diagnostics,
            "meal_budget": round(meal_budget),
            "cap": round(cap),
        }

    def build_draft(self, payload: dict) -> dict:
        pairs = []
        ids = set()
        meal_type = payload["meal_type"]
        roles = SNACK_ROLES if meal_type == "snack" else (*MAIN_ROLES, "fruit")
        for food_id, grams in payload["items"]:
            food = self.catalog.get(food_id)
            if food is None or food["group"] not in roles or grams not in food["portions"] or food_id in ids:
                return {"candidate": None, "reason": "Món, vai trò hoặc khẩu phần chưa được catalog hỗ trợ."}
            ids.add(food_id)
            pairs.append((food, grams))
        if not pairs or len(pairs) > 10:
            return {"candidate": None, "reason": "Mâm cần từ 1 đến 10 món."}
        prefs = payload["preferences"]
        excluded = set(prefs.excluded_foods) | set(payload.get("avoid", []))
        if any(f["id"] in excluded or self.catalog.has_allergen(f, set(prefs.allergens)) for f, _ in pairs):
            return {"candidate": None, "reason": "Mâm có món nằm trong danh sách dị ứng hoặc cần tránh."}
        budget = MEAL_SHARES[meal_type] * payload["profile"].cmax_kcal
        cap = min(payload["remaining_kcal"], 1.3 * budget)
        candidates = self._build([pairs], prefs, set(payload["recent_foods"]), cap, budget)
        return {"candidate": candidates[0] if candidates else None, "cap": cap, "meal_budget": budget,
                "reason": "Mâm vượt giới hạn calo của bữa hoặc lượng calo còn lại."}

    # ------------------------------------------------------------ tổ hợp
    @staticmethod
    def _main_combos(selected: dict[str, list[dict]], small_protein: bool) -> list[list[tuple[dict, float]]]:
        combos = []
        for carb, protein, veg in itertools.product(selected["carb"], selected["protein"], selected["veg"]):
            p_portion = min(protein["portions"]) if small_protein else protein["default_portion"]
            v_portion = veg["default_portion"]
            carb_portions = carb["portions"] if not small_protein else [min(carb["portions"])]
            for c_portion in carb_portions:
                combos.append([(carb, c_portion), (protein, p_portion), (veg, v_portion)])
        return combos

    @staticmethod
    def _snack_combos(selected: dict[str, list[dict]]) -> list[list[tuple[dict, float]]]:
        combos = []
        for f in selected["fruit"]:
            for p in f["portions"]:
                combos.append([(f, p)])
        for s in selected["snack"]:
            for p in s["portions"]:
                combos.append([(s, p)])
        for f, s in itertools.product(selected["fruit"][:3], selected["snack"]):
            combos.append([(f, min(f["portions"])), (s, min(s["portions"]))])
        return combos

    def _build(
        self,
        combos: list[list[tuple[dict, float]]],
        prefs: PreferencesIn,
        recent: set[str],
        cap: float,
        meal_budget: float,
    ) -> list[Candidate]:
        out: list[Candidate] = []
        seen: set[str] = set()
        for combo in combos:
            totals = plan_totals(combo)
            if totals["kcal"] > cap:
                continue
            key = "|".join(f"{f['id']}:{g:g}" for f, g in combo)
            if key in seen:
                continue
            seen.add(key)
            items = []
            for food, grams in combo:
                n = item_nutrition(food, grams)
                items.append(
                    PlanItem(
                        food_id=food["id"],
                        name=food["name"],
                        grams=grams,
                        role=food["group"],
                        kcal=round(n["kcal"], 1),
                        carb_g=round(n["carb_g"], 1),
                        fiber_g=round(n["fiber_g"], 1),
                        protein_g=round(n["protein_g"], 1),
                        fat_g=round(n["fat_g"], 1),
                        gl=round(n["gl"], 1),
                    )
                )
            taste = sum(self.food_pref_score(f, prefs, recent) for f, _ in combo) / len(combo)
            out.append(
                Candidate(
                    candidate_id="c-" + hashlib.sha1(key.encode()).hexdigest()[:10],
                    items=items,
                    totals=Totals(**totals),
                    prior_taste=round(taste, 3),
                )
            )
        return out
