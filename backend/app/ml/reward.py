"""Hàm phần thưởng và quy đổi phản hồi (DESIGN.md mục 5.2)."""

from __future__ import annotations

from ..config import RewardWeights


def satisfaction_from_feedback(rating_type: str, stars: int | None) -> float | None:
    """Quy đổi đánh giá thành mức hài lòng 0–1. Trả None nếu không dùng được (báo nôn)."""
    if rating_type == "heart":
        return 1.0
    if rating_type == "stars" and stars is not None:
        return (stars - 1) / 4.0
    if rating_type == "abandoned":
        return 0.0
    return None  # nausea: tín hiệu sức khoẻ, không tính như đánh giá khẩu vị


def glucose_score(g: float, t_low: float, t_high: float, scale: float) -> float:
    if g < t_low:
        return 0.0
    if g <= t_high:
        return 1.0
    return max(0.0, 1.0 - (g - t_high) / scale)


def reward(
    g_post: float,
    satisfaction: float,
    t_low: float,
    t_high: float,
    over_cmax: bool,
    weights: RewardWeights,
) -> float:
    r = weights.w_glucose * glucose_score(g_post, t_low, t_high, weights.over_target_scale)
    r += weights.w_satisfaction * satisfaction
    if over_cmax:
        r -= weights.cmax_penalty
    return round(r, 4)
