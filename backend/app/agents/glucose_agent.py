"""Glucose Context Agent: nhận / đồng bộ đường huyết trước ăn, quy đổi đơn vị, tính xu hướng."""

from __future__ import annotations

from datetime import datetime

import numpy as np

from ..db import Database
from ..nutrition import to_mgdl
from ..schemas import GlucoseContext
from .base import Agent, AgentError


class MockCGMAdapter:
    """Giả lập thiết bị CGM. Thiết bị thật (Bluetooth / API hãng) sẽ thay lớp này, giữ nguyên interface."""

    name = "cgm_mock"

    def __init__(self, available: bool = True):
        self.available = available

    def latest(self, user_id: int, db: Database, now: datetime) -> float:
        if not self.available:
            raise AgentError("CGM_UNAVAILABLE", "Không kết nối được thiết bị CGM")
        rng = np.random.default_rng(user_id * 100_003 + int(now.timestamp()) // 300)
        recent = db.recent_glucose(user_id, limit=1)
        if recent:
            base = recent[0]["value_mgdl"]
            value = 0.6 * base + 0.4 * 120 + rng.normal(0, 8)
        else:
            value = rng.normal(125, 12)
        return float(np.clip(value, 70, 250))


class GlucoseContextAgent(Agent):
    name = "glucose_context"

    def __init__(self, db: Database, cgm: MockCGMAdapter, min_valid: float, max_valid: float):
        super().__init__()
        self.db = db
        self.cgm = cgm
        self.min_valid = min_valid
        self.max_valid = max_valid
        self.handlers = {"BUILD_CONTEXT": self.build_context}

    def build_context(self, payload: dict) -> dict:
        user_id: int = payload["user_id"]
        now: datetime = payload["now"]
        unit = payload.get("unit", "mg/dL")
        if payload.get("use_cgm"):
            value = self.cgm.latest(user_id, self.db, now)
            source, unit = "cgm_mock", "mg/dL"
        elif payload.get("g_pre") is not None:
            value = to_mgdl(float(payload["g_pre"]), unit)
            source = "manual"
        else:
            raise AgentError("MISSING_GPRE", "Cần nhập đường huyết trước ăn hoặc bật đồng bộ CGM")

        trend = None
        recent = self.db.recent_glucose(user_id, limit=5)
        for r in recent:
            try:
                age_min = (now - datetime.fromisoformat(r["ts"])).total_seconds() / 60.0
            except ValueError:
                continue
            if 5 <= age_min <= 60:
                trend = round((value - r["value_mgdl"]) / age_min * 15.0, 1)
                break

        ctx = GlucoseContext(
            g_pre=round(value, 1),
            source=source,
            unit_original=unit,
            trend_per_15min=trend,
            unusual=not (self.min_valid <= value <= self.max_valid),
        )
        return {"context": ctx}
