"""Deterministic parsing shared by the task chatbot and corpus builder."""

from __future__ import annotations

import re
from dataclasses import dataclass
from fractions import Fraction

from .catalog import FoodCatalog, normalize, strip_accents

LABELS = (
    "MEAL_RECOMMENDATION", "FOOD_SUBSTITUTION", "FOOD_ADDITION", "FOOD_REMOVAL",
    "PORTION_INCREASE", "PORTION_DECREASE", "PORTION_CHANGE", "FOOD_COMPARISON",
    "EXPLAIN_RECOMMENDATION", "GLUCOSE_PREDICTION", "NUTRITION_QUERY", "CONFIRM_MEAL",
    "HEALTH_KNOWLEDGE", "GREETING", "OUT_OF_SCOPE",
)
EDITS = frozenset(LABELS[1:7])
NUMBER = r"\d+(?:[.,]\d+|/\d+)?|mot nua|phan nua|nua|mot|hai|ba|bon|nam"
UNIT = r"kg|g|gram|gam|lang|qua|bat|lat|mieng|khuc|hop|coc|nam|dia|mui"
AMOUNT = re.compile(rf"\b({NUMBER})\s*({UNIT})\b")
MASS = {"kg": 1000, "g": 1, "gram": 1, "gam": 1, "lang": 100}


def folded(text: str) -> str:
    return strip_accents(normalize(text))


def quantity(raw: str) -> Fraction:
    numbers = {"mot nua": "1/2", "phan nua": "1/2", "nua": "1/2", "mot": "1",
               "hai": "2", "ba": "3", "bon": "4", "nam": "5"}
    return Fraction(numbers.get(raw, raw).replace(",", "."))


@dataclass(frozen=True)
class FoodMention:
    text: str
    start: int
    end: int
    ids: tuple[str, ...]


def mentions(text: str, catalog: FoodCatalog) -> list[FoodMention]:
    # NFC and accent removal retain offsets for Vietnamese text in NFC.
    text = normalize(text)
    q = strip_accents(text)
    spans: dict[tuple[int, int], set[str]] = {}
    for alias, plain, ids in catalog.alias_index:
        for match in re.finditer(r"(?<!\w)" + re.escape(plain) + r"(?!\w)", q):
            surface = text[match.start():match.end()]
            if surface != plain and surface != alias:
                continue
            spans.setdefault(match.span(), set()).update(ids)
    selected: list[FoodMention] = []
    for (start, end), ids in sorted(spans.items(), key=lambda item: (item[0][0], -item[0][1])):
        # A fresh fruit alias inside an unlisted drink does not identify the drink.
        if all(catalog.get(fid)["group"] == "fruit" for fid in ids) and (
                re.search(r"\b(nuoc(?: ep)?|sinh to|siro)(?: tu)? $", q[:start])
                or re.match(r" (ep|xay)\b", q[end:])):
            continue
        if not selected or start >= selected[-1].end:
            selected.append(FoodMention(text[start:end], start, end, tuple(sorted(ids))))
    return selected


def resolve_amount(text: str, food: dict, current: float | None, intent: str) -> float | None:
    q = folded(text)
    if re.search(r"(?<!\w)[-−]\s*\d|\d+\s*(?:-|–|den|toi)\s*\d|\d+[.,]\d+[.,]\d+", q):
        return None
    amounts = list(AMOUNT.finditer(q))
    if len(amounts) > 1:
        return None
    if amounts:
        raw, unit = amounts[0].groups()
        try:
            value = quantity(raw)
        except (ValueError, ZeroDivisionError):
            return None
        if unit in MASS:
            grams = value * MASS[unit]
            prefix = q[:amounts[0].start()]
            if current is not None and re.search(r"\b(them|bot|di)\s*$", prefix):
                if intent in ("PORTION_INCREASE", "PORTION_DECREASE"):
                    grams = Fraction(current) + grams * (1 if intent == "PORTION_INCREASE" else -1)
            elif (current is not None and intent in ("PORTION_INCREASE", "PORTION_DECREASE")
                  and re.search(r"\b(tang|giam)\b", prefix) and not re.search(r"\b(len|xuong|con|den|thanh)\s*$", prefix)):
                return None
            return float(grams)
        hint = re.fullmatch(r"(\d+(?:/\d+)?) (\w+)(?: \w+)* ≈ (\d+(?:\.\d+)?) g",
                            folded(food.get("unit_hint") or ""))
        if hint and hint[2] == unit:
            return float(value * Fraction(hint[3]) / Fraction(hint[1]))
        return None
    if re.search(r"\d|\b(ml|mot nua|phan nua)\b", q):
        if current is not None and re.search(r"\b(mot nua|phan nua)\b", q) and not re.search(r"\d|\bml\b", q):
            return current / 2
        return None
    if current is not None and re.search(r"\bnua\b", q) and re.search(r"\b(con|an|lay|chi)\b", q):
        return current / 2
    if current is not None and intent in ("PORTION_INCREASE", "PORTION_DECREASE"):
        higher = intent == "PORTION_INCREASE"
        eligible = [g for g in food["portions"] if (g > current if higher else g < current)]
        return (min(eligible) if higher else max(eligible)) if eligible else None
    if intent in ("FOOD_ADDITION", "FOOD_SUBSTITUTION") and not re.search(r"\b(khau phan|so luong|it|nhieu)\b", q):
        return food["default_portion"]
    return None


def explicit_intent(text: str, has_food: bool = False) -> str | None:
    """Guard explicit actions and disambiguate them from ordinary food questions."""
    q = folded(text)
    patterns = (
        ("CONFIRM_MEAL", r"^(?:(?:minh|toi|em|hay|xin|vui long)\s+)*(?:chot|xac nhan)\b"
                         r".{0,24}\b(?:mam|phuong an|lua chon|ban nay)\b"),
        ("FOOD_COMPARISON", r"\b(so voi|so sanh|doi chieu|quay lai|hoan tac|lay lai ban|khoi phuc)\b"),
        ("EXPLAIN_RECOMMENDATION", r"\b(vi sao|tai sao|giai thich|ly do)\b.*\b(goi y|chon|mam|de xuat|phuong an)\b"),
        ("GLUCOSE_PREDICTION", r"\b(du doan|du bao|du kien|uoc tinh|predict)\b.*\b(duong huyet|mg/dl)\b"),
        ("NUTRITION_QUERY", r"\b(bao nhieu|tong cong|ham luong|chi so|thong tin dinh duong)\b.*\b(kcal|calo|dam|xo|beo|carb|gi|gl|tinh bot|protein)\b|\b(kcal|calo|carb|protein|gi|gl)\b.*\b(bao nhieu|the nao)\b"),
        ("MEAL_RECOMMENDATION", r"\b(goi y|nen an bua|recommend meal|len thuc don)\b"),
        ("CONFIRM_MEAL", r"\b(chot|xac nhan|chon|lay|dong y voi)\b.{0,24}\b(mam|phuong an|lua chon|ban nay)\b"),
        ("FOOD_SUBSTITUTION", r"\b(thay bang|thay the|doi sang|doi mon|chuyen sang)\b|\b(thay|doi|chuyen)\b.+\b(bang|sang)\b"),
        ("PORTION_DECREASE", r"\b(phan nua|mot nua|nua qua|nua bat|nua khau phan|giam khau phan|ha khau phan|giam luong)\b|\b(giam|ha|bot)\b.*\b(xuong|khau phan|gram|gam|g|kg)\b"),
        ("PORTION_INCREASE", r"\b(tang khau phan|tang luong|nhieu hon)\b|\btang\b.*\b(len|them|gram|gam|g|kg)\b"),
        ("FOOD_REMOVAL", r"\b(bo|bot|loai|lay ra)\b.*\b(di|ra|khoi|mon do|mon nay|mon vua)\b"),
        ("FOOD_ADDITION", r"^(?:cho |hay |minh muon |xin )?(them|bo sung)\b|\b(nua|them)\b.*\b(vao mam|vao phan|cung mam)\b"),
        ("PORTION_CHANGE", r"\b(can dung|de o muc|dat khau phan|doi khoi luong|dong dung|chinh khau phan|doi thanh)\b"),
        ("GREETING", r"^(chao|xin chao|hello|hi)[.! ]*$"),
    )
    for intent, pattern in patterns:
        if re.search(pattern, q):
            if intent == "FOOD_SUBSTITUTION" and AMOUNT.search(q) and not has_food:
                return "PORTION_CHANGE"
            return intent
    if has_food and AMOUNT.search(q) and re.search(r"\b(chinh|dat|chuyen|can|giu)\b", q):
        return "PORTION_CHANGE"
    return None
