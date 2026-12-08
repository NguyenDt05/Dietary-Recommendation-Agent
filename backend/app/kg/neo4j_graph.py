"""Neo4j-backed KG with the same explanation interface as KnowledgeGraph."""

from __future__ import annotations

import re
from collections import defaultdict

from neo4j import GraphDatabase

from ..schemas import KGPath
from .graph import GraphPath, KnowledgeGraph, OUTCOME_TYPES


_IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z_0-9]*\Z")


def _identifier(value: str) -> str:
    if not _IDENTIFIER.fullmatch(value):
        raise ValueError(f"Invalid Neo4j label or relationship type: {value!r}")
    return value


class Neo4jKnowledgeGraph:
    def __init__(self, source: KnowledgeGraph, uri: str, user: str, password: str, database: str):
        self.database = database
        self.catalog = source.catalog
        self._outcome_order = {
            node_id: index
            for index, node_id in enumerate(
                node_id for node_id, data in source.g.nodes(data=True) if data["type"] in OUTCOME_TYPES
            )
        }
        self._edge_order = {
            (source_id, target_id): index
            for source_id in source.g
            for index, target_id in enumerate(source.g.successors(source_id))
        }
        self.driver = GraphDatabase.driver(uri, auth=(user, password), connection_timeout=5.0)
        try:
            self.driver.verify_connectivity()
            self._sync(source)
        except Exception:
            self.driver.close()
            raise

    def close(self) -> None:
        self.driver.close()

    def _sync(self, source: KnowledgeGraph) -> None:
        """Import the same nodes and edges used by the NetworkX implementation."""
        nodes: dict[str, list[dict]] = defaultdict(list)
        edges: dict[str, list[dict]] = defaultdict(list)
        for node_id, data in source.g.nodes(data=True):
            node_type = _identifier(data["type"])
            nodes[node_type].append({"id": node_id, "props": {"id": node_id, **data}})
        for source_id, target_id, data in source.g.edges(data=True):
            relation = _identifier(data["relation"])
            edges[relation].append({"source_id": source_id, "target_id": target_id,
                                    "props": data})

        with self.driver.session(database=self.database) as session:
            session.run(
                "CREATE CONSTRAINT kg_node_id IF NOT EXISTS FOR (n:KGNode) REQUIRE n.id IS UNIQUE"
            ).consume()

            def write_graph(tx):
                tx.run('MATCH (:Food)-[r:HAS_GI_LEVEL {source: "note_gi_gl"}]->(:GILevel) DELETE r').consume()
                tx.run('MATCH (n:KGNode) WHERE n.id IN ["NUT_FIBER", "NUT_PROTEIN", "NUT_FAT", "NUT_LOW_CARB"] REMOVE n:Nutrient').consume()
                for node_type, rows in nodes.items():
                    tx.run(
                        f"UNWIND $rows AS row MERGE (n:KGNode {{id: row.id}}) "
                        f"SET n:{node_type}, n += row.props",
                        rows=rows,
                    ).consume()
                for relation, rows in edges.items():
                    tx.run(
                        f"UNWIND $rows AS row "
                        f"MATCH (s:KGNode {{id: row.source_id}}) "
                        f"MATCH (o:KGNode {{id: row.target_id}}) "
                        f"MERGE (s)-[r:{relation}]->(o) "
                        f"SET r += row.props",
                        rows=rows,
                    ).consume()

            session.execute_write(write_graph)

    def stats(self) -> dict:
        nodes = self.driver.execute_query(
            "MATCH (n:KGNode) RETURN count(n) AS count", database_=self.database, routing_="r"
        ).records[0]["count"]
        edges = self.driver.execute_query(
            "MATCH (:KGNode)-[r]->(:KGNode) RETURN count(r) AS count", database_=self.database, routing_="r"
        ).records[0]["count"]
        return {"nodes": nodes, "edges": edges}

    def explain_food(self, food_id: str, cutoff: int = 4) -> list[KGPath]:
        return [path.explanation() for path in self.food_paths(food_id, cutoff)]

    def food_paths(self, food_id: str, cutoff: int = 4) -> list[GraphPath]:
        if not isinstance(cutoff, int) or not 1 <= cutoff <= 10:
            raise ValueError("cutoff must be an integer between 1 and 10")
        records = self.driver.execute_query(
            f"MATCH p=(f:KGNode {{id: $food_id}})-[*1..{cutoff}]->(o:KGNode) "
            "WHERE o.type IN $outcome_types "
            "AND all(n IN nodes(p) WHERE n:KGNode) "
            "AND all(r IN relationships(p) WHERE r.relation IS NOT NULL) "
            "RETURN [n IN nodes(p) | n.id] AS ids, "
            "[n IN nodes(p) | n.label] AS labels, "
            "[n IN nodes(p) | n.type] AS types, "
            "[r IN relationships(p) | type(r)] AS relations, "
            "[r IN relationships(p) | r.source] AS sources, o.polarity AS polarity",
            food_id=food_id,
            outcome_types=list(OUTCOME_TYPES),
            database_=self.database,
            routing_="r",
        ).records
        good, caution = [], []
        for record in records:
            types = record["types"]
            score = 2.0 if types[-1] == "GlycemicOutcome" else 1.0
            score += 0.8 * sum(t == "PhysiologicalEffect" for t in types[1:-1])
            score -= 0.25 * len(types)
            bucket = caution if record["polarity"] == "caution" else good
            bucket.append((score, record))

        result = []
        for bucket, polarity in ((good, "good"), (caution, "caution")):
            if not bucket:
                continue
            # Match NetworkX's stable tie order: outcomes, then outgoing edge insertion order.
            bucket.sort(
                key=lambda item: (
                    -item[0],
                    len(item[1]["ids"]),
                    self._outcome_order[item[1]["ids"][-1]],
                    tuple(self._edge_order[pair] for pair in zip(item[1]["ids"], item[1]["ids"][1:])),
                )
            )
            row = bucket[0][1]
            result.append(GraphPath(row["ids"], row["labels"], row["relations"], row["sources"], polarity))
        return result
