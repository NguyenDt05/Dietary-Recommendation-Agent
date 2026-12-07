"""Danh mục món ăn: nạp foods.json và tra cứu theo id / bí danh."""

from __future__ import annotations

import json
import re
import unicodedata
from functools import cached_property
from pathlib import Path


def strip_accents(text: str) -> str:
    text = text.replace("đ", "d").replace("Đ", "D")
    return "".join(c for c in unicodedata.normalize("NFD", text) if unicodedata.category(c) != "Mn")


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFC", text.lower())
    return re.sub(r"\s+", " ", text).strip()


class FoodCatalog:
    def __init__(self, path: Path):
        raw = json.loads(path.read_text(encoding="utf-8"))
        self.meta: dict = raw.get("_meta", {})
        self.foods: list[dict] = raw["foods"]
        self.by_id: dict[str, dict] = {f["id"]: f for f in self.foods}
        if len(self.by_id) != len(self.foods):
            raise ValueError("foods.json có food_id trùng nhau")
        sources = self.meta.get("sources", {})
        allergen_codes = self.meta.get("allergen_codes", {})
        for food in self.foods:
            ref = food.get("nutrition_reference", {})
            if (ref.get("source_id") not in sources or not ref.get("version")
                    or not ref.get("reference_code") or "url" not in ref
                    or not ref.get("status")):
                raise ValueError(f"Nguồn dinh dưỡng thiếu hoặc không hợp lệ: {food['id']}")
            if ref["status"] == "verified" and (not ref["url"] or ref["source_id"] == "SRC_LEGACY_FOODS"):
                raise ValueError(f"Nguồn dinh dưỡng đã xác minh phải có URL: {food['id']}")
            gi_ref = food.get("gi_reference", {})
            if food.get("gi") is not None and (
                gi_ref.get("source_id") not in sources or not gi_ref.get("status")
            ):
                raise ValueError(f"Nguồn GI thiếu hoặc không hợp lệ: {food['id']}")
            if gi_ref.get("status") == "verified" and not (
                gi_ref.get("url") and gi_ref.get("reference_code") and gi_ref.get("version")
                and gi_ref.get("source_id") in sources
                and gi_ref.get("source_id") != "SRC_LEGACY_FOODS"
            ):
                raise ValueError(f"GI đã xác minh phải có URL và mã tham chiếu: {food['id']}")
            if food["default_portion"] not in food["portions"] or any(
                not isinstance(grams, (int, float)) or grams <= 0 for grams in food["portions"]
            ):
                raise ValueError(f"Khẩu phần không hợp lệ: {food['id']}")
            if any(a not in allergen_codes for a in food["allergens"]):
                raise ValueError(f"Mã dị ứng không hợp lệ: {food['id']}")
            if any(food[key] < 0 for key in ("kcal", "carb", "fiber", "protein", "fat")) or food["fiber"] > food["carb"]:
                raise ValueError(f"Giá trị dinh dưỡng không hợp lệ: {food['id']}")

    def get(self, food_id: str) -> dict | None:
        return self.by_id.get(food_id)

    def group(self, group: str) -> list[dict]:
        return [f for f in self.foods if f["group"] == group]

    @cached_property
    def alias_index(self) -> list[tuple[str, str, list[str]]]:
        """Danh sách (bí danh có dấu, bí danh không dấu, [food_id...]), sắp theo độ dài giảm dần."""
        index: dict[str, set[str]] = {}
        for f in self.foods:
            for alias in [f["name"], *f.get("aliases", [])]:
                index.setdefault(normalize(alias), set()).add(f["id"])
        rows = [(a, strip_accents(a), sorted(ids)) for a, ids in index.items()]
        rows.sort(key=lambda r: len(r[0]), reverse=True)
        return rows

    @cached_property
    def cooking_codes(self) -> list[str]:
        return sorted({f["cooking"] for f in self.foods})

    @cached_property
    def tag_codes(self) -> list[str]:
        return sorted({t for f in self.foods for t in f.get("tags", [])})

    @cached_property
    def allergen_codes(self) -> list[str]:
        return sorted(self.meta.get("allergen_codes", {}).keys())

    def has_allergen(self, food: dict, allergens: set[str]) -> bool:
        return bool(set(food.get("allergens", [])) & allergens)
