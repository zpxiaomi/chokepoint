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

CREATE TABLE IF NOT EXISTS runs (
    run_id      TEXT NOT NULL,
    seed        TEXT NOT NULL,
    phase       INTEGER NOT NULL,
    completed_at TEXT NOT NULL,
    brief_path  TEXT,
    PRIMARY KEY (run_id, phase)
);

CREATE TABLE IF NOT EXISTS phase_sessions (
    run_id     TEXT NOT NULL,
    phase      INTEGER NOT NULL,
    session_id TEXT NOT NULL,
    started_at TEXT NOT NULL,
    PRIMARY KEY (run_id, phase)
);
"""

PHASE_NAMES = {1: "expand", 2: "score", 3: "verify", 4: "brief"}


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

    # ── Run tracking ──────────────────────────────────────────────────────────

    def create_run(self, seed: str) -> str:
        run_id = datetime.now(timezone.utc).strftime("%Y-%m-%d_%H%M%S_%f")
        # Record existence of the run by inserting a sentinel row at phase 0
        with self._conn() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO runs VALUES (?,?,?,?,?)",
                (run_id, seed, 0, _now(), None),
            )
        return run_id

    def mark_phase_complete(self, run_id: str, phase: int, brief_path: str | None = None) -> None:
        with self._conn() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO runs VALUES (?,?,?,?,?)",
                (run_id, self._get_seed(run_id), phase, _now(), brief_path),
            )

    def is_phase_complete(self, run_id: str, phase: int) -> bool:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT 1 FROM runs WHERE run_id=? AND phase=?", (run_id, phase)
            ).fetchone()
        return row is not None

    def get_brief_path(self, run_id: str) -> str | None:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT brief_path FROM runs WHERE run_id=? AND phase=4", (run_id,)
            ).fetchone()
        return row["brief_path"] if row else None

    def list_runs(self) -> list[dict]:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT run_id, seed, phase, completed_at FROM runs ORDER BY run_id DESC"
            ).fetchall()
        runs: dict[str, dict] = {}
        for r in rows:
            rid = r["run_id"]
            if rid not in runs:
                runs[rid] = {"run_id": rid, "seed": r["seed"], "phases_done": set()}
            if r["phase"] > 0:
                runs[rid]["phases_done"].add(r["phase"])
        return list(runs.values())

    def get_latest_incomplete_run(self, seed: str | None = None) -> str | None:
        """Return the most recent run that hasn't completed all 4 phases."""
        for run in self.list_runs():
            if seed and run["seed"] != seed:
                continue
            if run["phases_done"] != {1, 2, 3, 4}:
                return run["run_id"]
        return None

    # ── Session tracking ──────────────────────────────────────────────────────

    def save_phase_session(self, run_id: str, phase: int, session_id: str) -> None:
        with self._conn() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO phase_sessions VALUES (?,?,?,?)",
                (run_id, phase, session_id, _now()),
            )

    def get_phase_session(self, run_id: str, phase: int) -> str | None:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT session_id FROM phase_sessions WHERE run_id=? AND phase=?",
                (run_id, phase),
            ).fetchone()
        return row["session_id"] if row else None

    def clear_phase_session(self, run_id: str, phase: int) -> None:
        with self._conn() as conn:
            conn.execute(
                "DELETE FROM phase_sessions WHERE run_id=? AND phase=?",
                (run_id, phase),
            )

    def _get_seed(self, run_id: str) -> str:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT seed FROM runs WHERE run_id=? LIMIT 1", (run_id,)
            ).fetchone()
        return row["seed"] if row else ""
