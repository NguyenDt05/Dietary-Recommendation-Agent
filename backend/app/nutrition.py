"""Các phép tính dinh dưỡng cơ bản: BMI, GL, tổng dinh dưỡng mâm cơm, năng lượng vận động."""

from __future__ import annotations

from typing import Iterable

MMOL_TO_MGDL = 18.0


def to_mgdl(value: float, unit: str) -> float:
    return value * MMOL_TO_MGDL if unit == "mmol/L" else value


def bmi(weight_kg: float, height_cm: float) -> float:
    h = height_cm / 100.0
    return round(weight_kg / (h * h), 1)


def bmi_category(value: float) -> str:
    """Phân loại BMI theo ngưỡng thường dùng cho người châu Á (WHO khu vực Tây Thái Bình Dương)."""
    if value < 18.5:
        return "Thiếu cân"
    if value < 23:
        return "Bình thường"
    if value < 25:
        return "Thừa cân"
    return "Béo phì"


def gi_category(gi: float | None) -> str | None:
    if gi is None:
        return None
    if gi <= 55:
        return "low"
    if gi < 70:
        return "medium"
    return "high"


def verified_gi(food: dict) -> float | None:
    """Only expose food-specific GI when its measurement reference is verified."""
    return food.get("gi") if food.get("gi_reference", {}).get("status") == "verified" else None


def item_nutrition(food: dict, grams: float) -> dict:
    """Dinh dưỡng của một món với khối lượng `grams` (gram)."""
    f = grams / 100.0
    carb = food["carb"] * f
    fiber = food["fiber"] * f
    avail = max(carb - fiber, 0.0)
    gi = food.get("gi") or 0
    return {
        "kcal": food["kcal"] * f,
        "carb_g": carb,
        "fiber_g": fiber,
        "protein_g": food["protein"] * f,
        "fat_g": food["fat"] * f,
        "avail_carb_g": avail,
        "gl": gi * avail / 100.0,
    }


def plan_totals(items: Iterable[tuple[dict, float]]) -> dict:
    keys = ("kcal", "carb_g", "avail_carb_g", "fiber_g", "protein_g", "fat_g", "gl")
    total = {k: 0.0 for k in keys}
    for food, grams in items:
        n = item_nutrition(food, grams)
        for k in keys:
            total[k] += n[k]
    return {k: round(v, 1) for k, v in total.items()}


def activity_kcal(met: float, weight_kg: float, minutes: float) -> float:
    """kcal ≈ MET × cân nặng (kg) × thời gian (giờ)."""
    return met * weight_kg * minutes / 60.0


def walking_minutes_for(kcal: float, weight_kg: float, met: float = 3.0) -> int:
    """Số phút đi bộ nhẹ để tiêu hao lượng kcal cho trước, làm tròn 5 phút, giới hạn 10–45 phút."""
    if kcal <= 0 or weight_kg <= 0:
        return 0
    minutes = kcal / (met * weight_kg / 60.0)
    minutes = 5 * round(minutes / 5)
    return int(max(10, min(45, minutes)))
