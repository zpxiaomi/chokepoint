from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from .models import Brief, ChokepointScore, Edge, Node


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


CREATE_TABLES = """
CREATE TABLE IF NOT EXISTS nodes (
    id TEXT PRIMARY KEY,
    type TEXT NOT NULL,
    name TEXT NOT NULL,
    description TEXT,
    source_url TEXT NOT NULL,
    source_date TEXT,
    fetched_at TEXT
);

CREATE TABLE IF NOT EXISTS edges (
    from_id TEXT NOT NULL,
    to_id TEXT NOT NULL,
    relationship TEXT NOT NULL,
    source_url TEXT NOT NULL,
    source_date TEXT,
    fetched_at TEXT,
    PRIMARY KEY (from_id, to_id, relationship)
);

CREATE TABLE IF NOT EXISTS scores (
    node_id TEXT PRIMARY KEY,
    data TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS briefs (
    node_id TEXT PRIMARY KEY,
    data TEXT NOT NULL
);
"""


class GraphStore:
    def __init__(self, db_path: str = "data/graph.db") -> None:
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._db_path = db_path
        self._init()

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self._db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init(self) -> None:
        with self._conn() as conn:
            conn.executescript(CREATE_TABLES)

    def add_node(self, node: Node) -> None:
        with self._conn() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO nodes VALUES (?,?,?,?,?,?,?)",
                (node.id, node.type, node.name, node.description,
                 node.source_url, node.source_date, node.fetched_at or _now()),
            )

    def add_edge(self, edge: Edge) -> None:
        with self._conn() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO edges VALUES (?,?,?,?,?,?)",
                (edge.from_id, edge.to_id, edge.relationship,
                 edge.source_url, edge.source_date, edge.fetched_at or _now()),
            )

    def get_nodes(self) -> list[Node]:
        with self._conn() as conn:
            rows = conn.execute("SELECT * FROM nodes").fetchall()
        return [Node(**dict(r)) for r in rows]

    def get_edges(self) -> list[Edge]:
        with self._conn() as conn:
            rows = conn.execute("SELECT * FROM edges").fetchall()
        return [Edge(**dict(r)) for r in rows]

    def add_score(self, score: ChokepointScore) -> None:
        with self._conn() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO scores VALUES (?,?)",
                (score.node_id, score.model_dump_json()),
            )

    def get_scores(self) -> list[ChokepointScore]:
        with self._conn() as conn:
            rows = conn.execute("SELECT data FROM scores").fetchall()
        return [ChokepointScore.model_validate_json(r["data"]) for r in rows]

    def add_brief(self, brief: Brief) -> None:
        with self._conn() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO briefs VALUES (?,?)",
                (brief.node_id, brief.model_dump_json()),
            )

    def get_briefs(self) -> list[Brief]:
        with self._conn() as conn:
            rows = conn.execute("SELECT data FROM briefs").fetchall()
        return [Brief.model_validate_json(r["data"]) for r in rows]

    def get_top_candidates(self, n: int = 5) -> list[tuple[str, float]]:
        scores = self.get_scores()
        ranked = sorted(scores, key=lambda s: s.composite_score, reverse=True)
        return [(s.node_id, s.composite_score) for s in ranked[:n]]
