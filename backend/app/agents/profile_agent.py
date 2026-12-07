"""Profile Agent: hồ sơ, sở thích và sổ calo trong ngày."""

from __future__ import annotations

from datetime import datetime

from ..catalog import FoodCatalog
from ..db import Database
from ..nutrition import bmi, bmi_category
from ..schemas import PreferencesIn, ProfileIn
from .base import Agent, AgentError


class ProfileAgent(Agent):
    name = "profile"

    def __init__(self, db: Database, catalog: FoodCatalog):
        super().__init__()
        self.db = db
        self.catalog = catalog
        self.handlers = {"GET_PROFILE": self.get_profile, "CALORIE_LEDGER": self.calorie_ledger}

    def get_profile(self, payload: dict) -> dict:
        user_id: int = payload["user_id"]
        now: datetime = payload["now"]
        raw = self.db.get_profile(user_id)
        if raw is None:
            raise AgentError("PROFILE_MISSING", "Người dùng chưa hoàn tất hồ sơ")
        profile = ProfileIn(**raw)
        prefs = PreferencesIn(**(self.db.get_preferences(user_id) or {}))
        b = bmi(profile.weight_kg, profile.height_cm)
        ledger = self.calorie_ledger({"user_id": user_id, "now": now, "cmax": profile.cmax_kcal})
        recent = self.db.recent_meal_logs(user_id, limit=3)
        recent_foods = [it["food_id"] for m in recent for it in m["items"]]
        return {
            "profile": profile,
            "preferences": prefs,
            "bmi": b,
            "bmi_category": bmi_category(b),
            "ledger": ledger,
            "recent_foods": recent_foods,
        }

    def calorie_ledger(self, payload: dict) -> dict:
        user_id: int = payload["user_id"]
        now: datetime = payload["now"]
        cmax: int = payload["cmax"]
        meals = self.db.meals_on_date(user_id, now.date().isoformat())
        consumed = round(sum(m["totals"]["kcal"] for m in meals), 1)
        return {
            "date": now.date().isoformat(),
            "consumed": consumed,
            "remaining": round(cmax - consumed, 1),
            "cmax": cmax,
            "meals": [{"meal_type": m["meal_type"], "kcal": m["totals"]["kcal"], "eaten_at": m["eaten_at"]} for m in meals],
        }
