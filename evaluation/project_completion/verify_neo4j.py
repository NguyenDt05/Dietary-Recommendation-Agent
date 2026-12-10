"""Verify the application adapter on an explicitly selected, isolated loopback database."""
import argparse
import json
import socket
from collections import Counter
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

import neo4j
from fastapi.testclient import TestClient

from backend.app.catalog import FoodCatalog
from backend.app.config import Settings
from backend.app.kg.graph import KnowledgeGraph
from backend.app.kg.neo4j_graph import Neo4jKnowledgeGraph
from backend.app.main import create_app
from backend.app.services import build_services


PATH_QUERY = """
MATCH p=(:KGNode {id: $food_id})-[*1..4]->(o:KGNode)
WHERE o.type IN ['GlycemicOutcome', 'EnergyOutcome']
  AND all(n IN nodes(p) WHERE n:KGNode)
  AND all(r IN relationships(p) WHERE r.relation IS NOT NULL)
RETURN [n IN nodes(p) | n.id] AS nodes,
       [r IN relationships(p) | type(r)] AS relations,
       [r IN relationships(p) | r.source] AS sources, o.polarity AS polarity
ORDER BY length(p), nodes, relations
"""


def snapshot(session):
    nodes = session.run("MATCH (n) RETURN n.id AS id, labels(n) AS labels, properties(n) AS props").data()
    edges = session.run("MATCH (s)-[r]->(o) RETURN s.id AS s, type(r) AS r, o.id AS o, properties(r) AS props").data()
    node_map = {row["id"]: (sorted(row["labels"]), row["props"]) for row in nodes}
    edge_map = {(row["s"], row["r"], row["o"]): row["props"] for row in edges}
    return node_map, edge_map, len(nodes), len(edges)


def verify_classroom_example(session):
    tx = session.begin_transaction()
    try:
        tx.run("CREATE (:Patient {id: 'DEMO_P01', display_name: 'Demo patient'})").consume()
        tx.run("MERGE (d:Disease {id: 'DEMO_D01'}) ON CREATE SET d.name = 'Type 2 diabetes'").consume()
        tx.run(
            "MATCH (p:Patient {id: 'DEMO_P01'}), (d:Disease {id: 'DEMO_D01'}) "
            "MERGE (p)-[r:HAS_DEMO_DIAGNOSIS]->(d) SET r.source = 'classroom_example'"
        ).consume()
        record = tx.run(
            "MATCH (p:Patient)-[r:HAS_DEMO_DIAGNOSIS]->(d:Disease) WHERE p.id = 'DEMO_P01' "
            "RETURN p.display_name AS patient, d.name AS disease, r.source AS provenance"
        ).single(strict=True).data()
    finally:
        tx.rollback()
    assert record == {"patient": "Demo patient", "disease": "Type 2 diabetes", "provenance": "classroom_example"}
    remaining = session.run("MATCH (n) WHERE n:Patient OR n:Disease RETURN count(n) AS n").single(strict=True)["n"]
    assert remaining == 0
    return {"result": record, "persisted_demo_nodes": remaining, "rolled_back": True}


def api_probe(settings, expected):
    with TemporaryDirectory(prefix="dietary-neo4j-") as directory:
        services = build_services(replace(settings, db_path=str(Path(directory) / "demo.db")))
        with closing(services.db), TestClient(create_app(services)) as client:
            health = client.get("/api/health").json()
            assert health["kg_backend"] == expected, health
            chat = client.post("/api/chat", json={"message": "Cơm gạo lứt trong đồ thị tri thức có đường giải thích nào?"})
            assert chat.status_code == 200 and "query_knowledge_graph" in chat.json()["tool_calls"], chat.text
            user = client.post("/api/users", json={"display_name": "Fixture"}).json()
            token = {"Authorization": f"Bearer {user['access_token']}"}
            target = f"/api/users/{user['id']}"
            profile = client.put(f"{target}/profile", headers=token,
                                 json={"age": 55, "weight_kg": 62, "height_cm": 160, "cmax_kcal": 1800})
            assert profile.status_code == 200, profile.text
            rec = client.post(f"{target}/recommendations", headers=token,
                              json={"meal_type": "lunch", "g_pre": 130})
            assert rec.status_code == 200 and rec.json()["options"], rec.text
            rows = services.db._all(
                "SELECT receiver, type, ok, detail FROM audit_log "
                "WHERE receiver = 'knowledge' ORDER BY id", ()
            )
            trace = [dict(row) for row in rows]
            for message in ("QUERY_GRAPH", "EXPLAIN"):
                assert any(row["type"] == message and row["ok"] for row in trace), trace
            return {"health": health, "chat": chat.json(), "recommendation_status": rec.json()["status"],
                    "knowledge_trace": trace}


def verify(settings, uri, database):
    target = urlsplit(uri)
    if (uri != settings.neo4j_uri or database != settings.neo4j_database
            or target.scheme != "bolt" or target.hostname != "127.0.0.1"
            or not target.port or target.port == 7687 or target.username or target.password):
        raise ValueError("Select the configured isolated Bolt loopback URI on a dedicated port and database")
    with socket.create_connection((target.hostname, target.port), timeout=3):
        pass
    catalog = FoodCatalog(settings.data_dir / "foods.json")
    source = KnowledgeGraph(catalog, settings.data_dir / "kg_triples.json")
    nodes = {key: (sorted(["KGNode", props["type"]]), {"id": key, **{k: v for k, v in props.items() if v is not None}})
             for key, props in source.g.nodes(data=True)}
    edges = {(start, props["relation"], end): props for start, end, props in source.g.edges(data=True)}
    expected = (nodes, edges, len(nodes), len(edges))
    auth = (settings.neo4j_user, settings.neo4j_password)
    with neo4j.GraphDatabase.driver(uri, auth=auth, connection_timeout=5) as driver:
        driver.verify_connectivity()
        with driver.session(database=database) as session:
            assert session.run("RETURN 1 AS ok").single(strict=True)["ok"] == 1
            server = session.run("CALL dbms.components() YIELD name, versions, edition RETURN *").data()
            before = snapshot(session)
            if before != ({}, {}, 0, 0) and before != expected:
                raise ValueError("Target DB already contains data other than the exact expected demo graph")
        for _ in range(2):
            graph = Neo4jKnowledgeGraph(source, uri, *auth, database)
            graph.close()
            with driver.session(database=database) as session:
                assert snapshot(session) == expected, "Property/label/edge parity failed"
        graph = Neo4jKnowledgeGraph(source, uri, *auth, database)
        cases = [(food["id"], cutoff) for food in catalog.foods for cutoff in (1, 4)]
        cases += [("F_UNKNOWN", 1), ("F_UNKNOWN", 4)]
        try:
            for food_id, cutoff in cases:
                assert graph.food_paths(food_id, cutoff) == source.food_paths(food_id, cutoff), (food_id, cutoff)
        finally:
            graph.close()
        with driver.session(database=database) as session:
            paths = session.run(PATH_QUERY, food_id="F_COM_GAO_LUT").data()
            assert any(len(path["relations"]) == 4 for path in paths)
            constraints = session.run("SHOW CONSTRAINTS YIELD name, type, labelsOrTypes, properties RETURN *").data()
            assert any(row["labelsOrTypes"] == ["KGNode"] and row["properties"] == ["id"]
                       and row["type"] == "UNIQUENESS" for row in constraints)
            classroom = verify_classroom_example(session)
            assert snapshot(session) == expected, "Classroom query changed the business graph"
    profiles = {"neo4j": api_probe(settings, "neo4j"),
                "networkx": api_probe(replace(settings, kg_backend="networkx"), "networkx")}
    with socket.socket() as unavailable:
        unavailable.bind(("127.0.0.1", 0))
        fallback_settings = replace(settings, neo4j_uri=f"bolt://127.0.0.1:{unavailable.getsockname()[1]}")
        profiles["fallback"] = api_probe(fallback_settings, "networkx")
    assert any(row["type"] == "NEO4J_FALLBACK_NETWORKX" for row in profiles["fallback"]["knowledge_trace"])
    try:
        build_services(replace(settings, db_path=":memory:", neo4j_password=""))
    except ValueError as error:
        assert str(error) == "NEO4J_PASSWORD is required when KG_BACKEND=neo4j"
    else:
        raise AssertionError("Missing credentials accepted")
    return {"uri": uri, "database": database, "server": server, "driver": neo4j.__version__, "return_1": 1,
            "first_sync_started_empty": before == ({}, {}, 0, 0), "sync_passes": 2, "diff": [],
            "stats": source.stats(), "node_types": dict(sorted(Counter(p["type"] for p in source.g.nodes.values()).items())),
            "edge_types": dict(sorted(Counter(key[1] for key in edges).items())),
            "constraints": constraints, "ranked_path_cases": len(cases), "raw_brown_rice_paths": paths,
            "classroom_transaction": classroom,
            "profiles": profiles, "missing_password": "rejected"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--isolated-uri", required=True)
    parser.add_argument("--isolated-database", required=True)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    settings = Settings(kg_backend="neo4j", llm_provider="none", prediction_model="bayesian", random_seed=123)
    result = verify(settings, args.isolated_uri, args.isolated_database)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Neo4j: {result['stats']}, {result['ranked_path_cases']} ranked path comparisons, 3 API profiles")


if __name__ == "__main__":
    main()
