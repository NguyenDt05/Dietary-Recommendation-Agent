"""Consistency and query tests for the shared NetworkX/Neo4j graph data."""

import copy
import json

import networkx as nx
import pytest

from app.catalog import FoodCatalog
from app.kg.neo4j_graph import Neo4jKnowledgeGraph
from export_kg_cypher import render


def test_food_references_and_graph_values(svc):
    graph = svc.kg.g
    catalog = svc.catalog
    assert len(catalog.foods) == len(catalog.by_id) == 62
    for food in catalog.foods:
        fid = food["id"]
        ref = food["nutrition_reference"]
        assert ref["source_id"] in catalog.meta["sources"]
        assert ref["reference_code"] == fid
        assert ref["status"] == "unverified_estimate"
        assert graph.nodes[fid]["type"] == "Food"
        assert graph.edges[fid, ref["source_id"]]["relation"] == "HAS_NUTRITION_SOURCE"
        for field, code in (("kcal", "KCAL"), ("carb", "CARB"),
                            ("fiber", "FIBER"), ("protein", "PROTEIN"), ("fat", "FAT")):
            edge = graph.edges[fid, f"NUTRIENT_{code}"]
            assert edge["relation"] == "HAS_NUTRIENT"
            assert edge["value"] == food[field]
            assert edge["per_grams"] == 100
            assert edge["source"] == ref["source_id"]
        for allergen in food["allergens"]:
            assert graph.edges[fid, f"ALLERGEN_{allergen.upper()}"]["relation"] == "HAS_ALLERGEN"
        for grams in food["portions"]:
            edge = graph.edges[fid, f"PORTION_{fid}_{grams}G"]
            assert edge["relation"] == "HAS_PORTION"
            assert edge["is_default"] == (grams == food["default_portion"])


def test_no_unsupported_gi_or_medical_food_links(svc):
    graph = svc.kg.g
    for _, _, edge in graph.edges(data=True):
        assert edge["source"] in graph
        assert graph.nodes[edge["source"]]["type"] == "Source"
    for food in svc.catalog.foods:
        fid = food["id"]
        assert food["gi_reference"]["status"] != "verified"
        assert not any(data["relation"] == "HAS_GI_LEVEL" for _, data in graph[fid].items())
        assert not any(graph.nodes[target]["type"] == "Condition" for target in graph[fid])
    assert graph.nodes["SRC_USDA_FDC"]["status"] == "reference_only"
    assert graph.nodes["SRC_LEGACY_FOODS"]["url"] is None
    assert graph.nodes["NUT_FIBER"]["type"] == "NutrientProperty"
    assert graph.nodes["NUTRIENT_FIBER"]["type"] == "Nutrient"
    assert graph.edges["SRC_ADA_PLATE", "COND_DIABETES"]["relation"] == "PROVIDES_GUIDANCE_FOR"
    assert not graph.has_edge("F_BI_DO_HAP", "GRP_NONSTARCHY_VEG")
    assert nx.has_path(graph, "F_COM_GAO_LUT", "NUTRIENT_CARB")


def test_catalog_rejects_missing_provenance(tmp_path, svc):
    data = {"_meta": copy.deepcopy(svc.catalog.meta), "foods": copy.deepcopy(svc.catalog.foods)}
    data["foods"][0]["nutrition_reference"]["source_id"] = "SRC_UNKNOWN"
    path = tmp_path / "foods.json"
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(ValueError, match="Nguồn dinh dưỡng"):
        FoodCatalog(path)

    data["foods"][0]["nutrition_reference"]["source_id"] = "SRC_LEGACY_FOODS"
    data["foods"][0]["gi_reference"].update(
        status="verified", url="https://fdc.nal.usda.gov/", version="web"
    )
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(ValueError, match="GI đã xác minh"):
        FoodCatalog(path)


def test_cypher_export_is_current_and_idempotent_shape(svc):
    from app.config import DATA_DIR

    cypher = (DATA_DIR / "knowledge_graph.cypher").read_text(encoding="utf-8")
    assert cypher == render(svc.kg)
    statements = [line for line in cypher.splitlines() if line.startswith(("MERGE (n:KGNode", "MATCH (s:KGNode"))]
    assert len(statements) == svc.kg.g.number_of_nodes() + svc.kg.g.number_of_edges()
    assert all("MERGE " in line for line in statements)
    assert "CREATE CONSTRAINT kg_node_id IF NOT EXISTS" in cypher
    assert "HAS_NUTRIENT" in cypher and "HAS_ALLERGEN" in cypher and "HAS_PORTION" in cypher


def test_neo4j_sync_uses_same_properties_and_merge(svc):
    class Result:
        def consume(self):
            return None

    class Tx:
        def __init__(self):
            self.commands = []

        def run(self, query, **params):
            self.commands.append((query, params))
            return Result()

    class Session:
        def __init__(self, tx):
            self.tx = tx

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def run(self, query, **params):
            return self.tx.run(query, **params)

        def execute_write(self, callback):
            callback(self.tx)

    class Driver:
        def __init__(self, tx):
            self.tx = tx

        def session(self, **_):
            return Session(self.tx)

    tx = Tx()
    neo = Neo4jKnowledgeGraph.__new__(Neo4jKnowledgeGraph)
    neo.driver = Driver(tx)
    neo.database = "test"
    neo._sync(svc.kg)
    first = copy.deepcopy(tx.commands)
    neo._sync(svc.kg)
    assert tx.commands == first + first
    assert all("MERGE " in query for query, params in first if params.get("rows"))
    rows = [row for _, params in first for row in params.get("rows", [])]
    assert sum("source_id" not in row for row in rows) == svc.kg.g.number_of_nodes()
    assert sum("source_id" in row for row in rows) == svc.kg.g.number_of_edges()
    nutrient = next(row for row in rows if row.get("props", {}).get("relation") == "HAS_NUTRIENT")
    assert nutrient["props"]["value"] >= 0
    assert nutrient["props"]["status"] == "unverified_estimate"
