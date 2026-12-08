"""Đồ thị tri thức: món ăn → đặc điểm dinh dưỡng → cơ chế sinh lý → kết quả đường huyết."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import networkx as nx

from ..catalog import FoodCatalog
from ..nutrition import gi_category
from ..schemas import KGPath

OUTCOME_TYPES = {"GlycemicOutcome", "EnergyOutcome"}


@dataclass(frozen=True)
class GraphPath:
    node_ids: list[str]
    labels: list[str]
    relations: list[str]
    edge_sources: list[str]
    polarity: str

    def explanation(self) -> KGPath:
        return KGPath(nodes=self.labels, sources=list(dict.fromkeys(s for s in self.edge_sources if s)),
                      polarity=self.polarity)


class KnowledgeGraph:
    def __init__(self, catalog: FoodCatalog, triples_path: Path):
        self.catalog = catalog
        self.g = nx.DiGraph()
        raw = json.loads(triples_path.read_text(encoding="utf-8"))
        for n in raw["nodes"]:
            self.g.add_node(n["id"], label=n["label"], type=n["type"], polarity=n.get("polarity"))
        for e in raw["edges"]:
            self._add_edge(e["s"], e["r"], e["o"], e.get("source", ""))
        self._add_reference_nodes(catalog)
        for food in catalog.foods:
            self._add_food(food)

    def _add_reference_nodes(self, catalog: FoodCatalog) -> None:
        sources = catalog.meta["sources"]
        for source_id, source in sources.items():
            self.g.add_node(source_id, type="Source", label=source["title"],
                            url=source.get("url"), version=source["version"],
                            reference_code=source["reference_code"], status=source["status"])
        # The corpus notes are local paraphrases, not verified primary records.
        for source_id in {data["source"] for _, _, data in self.g.edges(data=True) if data.get("source")}:
            if source_id in self.g:
                continue
            self.g.add_node(source_id, type="Source", label=source_id,
                            url=None, version="local", reference_code=source_id,
                            status="summary_unverified",
                            path=f"backend/data/corpus/{source_id}.md")
        self.g.add_node("COND_DIABETES", type="Condition", label="Đái tháo đường")
        self._add_edge("SRC_ADA_PLATE", "PROVIDES_GUIDANCE_FOR", "COND_DIABETES", "SRC_ADA_PLATE")

        for code, label in catalog.meta["allergen_codes"].items():
            self.g.add_node(f"ALLERGEN_{code.upper()}", type="Allergen", label=label, code=code)
        for code, label, unit in (("KCAL", "Năng lượng", "kcal"),
                                   ("CARB", "Carbohydrate toàn phần", "g"),
                                   ("FIBER", "Chất xơ", "g"),
                                   ("PROTEIN", "Protein", "g"),
                                   ("FAT", "Chất béo", "g")):
            self.g.add_node(f"NUTRIENT_{code}", type="Nutrient", label=label, unit=unit)

    # ------------------------------------------------------------ dựng đồ thị
    def _add_edge(self, s: str, r: str, o: str, source: str, **properties) -> None:
        if s not in self.g or o not in self.g:
            raise ValueError(f"Cạnh KG trỏ tới nút chưa khai báo: {s} -{r}-> {o}")
        self.g.add_edge(s, o, relation=r, source=source, **properties)

    def _add_food(self, food: dict) -> None:
        fid = food["id"]
        self.g.add_node(fid, label=food["name"], type="Food", polarity=None)
        ref = food["nutrition_reference"]
        self._add_edge(fid, "HAS_NUTRITION_SOURCE", ref["source_id"], ref["source_id"],
                       reference_code=ref["reference_code"], status=ref["status"])
        for field, code in (("kcal", "KCAL"), ("carb", "CARB"),
                            ("fiber", "FIBER"), ("protein", "PROTEIN"), ("fat", "FAT")):
            self._add_edge(fid, "HAS_NUTRIENT", f"NUTRIENT_{code}", ref["source_id"],
                           value=food[field], unit="kcal" if field == "kcal" else "g",
                           per_grams=100, reference_code=ref["reference_code"], status=ref["status"])
        for allergen in food["allergens"]:
            self._add_edge(fid, "HAS_ALLERGEN", f"ALLERGEN_{allergen.upper()}", ref["source_id"],
                           status="catalog_unverified")
        for grams in food["portions"]:
            portion_id = f"PORTION_{fid}_{grams}G"
            self.g.add_node(portion_id, type="Portion", label=f"{grams} g", grams=grams)
            self._add_edge(fid, "HAS_PORTION", portion_id, ref["source_id"],
                           is_default=grams == food["default_portion"], status="catalog_unverified")
        group = food["group"]
        avail_carb = food["carb"] - food["fiber"]
        if group == "veg":
            self._add_edge(fid, "BELONGS_TO", "GRP_NONSTARCHY_VEG", "note_plate_method")
        if food.get("gi") is not None and food.get("gi_reference", {}).get("status") == "verified":
            level = {"low": "GI_LOW", "medium": "GI_MEDIUM", "high": "GI_HIGH"}[gi_category(food["gi"])]
            gi_ref = food["gi_reference"]
            self._add_edge(fid, "HAS_GI_LEVEL", level, gi_ref["source_id"],
                           reference_code=gi_ref["reference_code"], status="verified",
                           value=food["gi"])
        verified_nutrition = ref["status"] == "verified"
        if verified_nutrition and food["fiber"] >= 2.5 and group != "veg":
            self._add_edge(fid, "RICH_IN", "NUT_FIBER", "note_fiber")
        if verified_nutrition and food["protein"] >= 12:
            self._add_edge(fid, "RICH_IN", "NUT_PROTEIN", "note_protein_fat")
        if verified_nutrition and food["fat"] >= 10:
            self._add_edge(fid, "RICH_IN", "NUT_FAT", "note_protein_fat")
        if verified_nutrition and group == "protein" and avail_carb < 5:
            self._add_edge(fid, "HAS_PROPERTY", "NUT_LOW_CARB", "note_plate_method")
        if "nguyen_hat" in food.get("tags", []):
            self._add_edge(fid, "BELONGS_TO", "GRP_WHOLE_GRAIN", "note_whole_grains")
        if food["cooking"] in ("luoc", "hap"):
            self._add_edge(fid, "COOKED_BY", "COOK_LOW_FAT", "note_cooking_methods")
        if group == "carb" and food["name"].lower().startswith("cháo") and "nguyen_hat" not in food.get("tags", []):
            self._add_edge(fid, "COOKED_BY", "COOK_WELL_DONE", "note_cooking_methods")

    # ------------------------------------------------------------ truy vấn
    def label(self, node: str) -> str:
        return self.g.nodes[node]["label"]

    def _path_score(self, path: list[str]) -> float:
        target = self.g.nodes[path[-1]]
        score = 2.0 if target["type"] == "GlycemicOutcome" else 1.0
        score += 0.8 * sum(1 for n in path[1:-1] if self.g.nodes[n]["type"] == "PhysiologicalEffect")
        score -= 0.25 * len(path)
        return score

    def explain_food(self, food_id: str, cutoff: int = 4) -> list[KGPath]:
        """Trả về tối đa 2 đường giải thích: một đường có lợi và một đường cần lưu ý (nếu có)."""
        return [path.explanation() for path in self.food_paths(food_id, cutoff)]

    def food_paths(self, food_id: str, cutoff: int = 4) -> list[GraphPath]:
        if food_id not in self.g:
            return []
        good: list[tuple[float, list[str]]] = []
        caution: list[tuple[float, list[str]]] = []
        outcomes = [n for n, d in self.g.nodes(data=True) if d["type"] in OUTCOME_TYPES]
        for out in outcomes:
            for path in nx.all_simple_paths(self.g, food_id, out, cutoff=cutoff):
                bucket = caution if self.g.nodes[out].get("polarity") == "caution" else good
                bucket.append((self._path_score(path), path))
        result: list[KGPath] = []
        for bucket, polarity in ((good, "good"), (caution, "caution")):
            if not bucket:
                continue
            bucket.sort(key=lambda t: (-t[0], len(t[1])))
            path = bucket[0][1]
            edges = [self.g.edges[a, b] for a, b in zip(path, path[1:])]
            result.append(GraphPath(path, [self.label(n) for n in path], [edge["relation"] for edge in edges],
                                    [edge["source"] for edge in edges], polarity))
        return result

    def stats(self) -> dict:
        return {"nodes": self.g.number_of_nodes(), "edges": self.g.number_of_edges()}
