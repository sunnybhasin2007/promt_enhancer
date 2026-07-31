"""Queryable trace persistence backed by SQLite (single file, zero deps).

List/dict fields of a TraceEvent are JSON-encoded into TEXT columns so the
store stays dependency-free while remaining queryable on the scalar columns
that matter for governance (run_id, deviation_flag, halted, ...).
"""

from __future__ import annotations

import json
import sqlite3
from typing import Any, Optional

from .trace import TraceEvent

# Columns stored as JSON text blobs rather than scalars.
_JSON_FIELDS = {
    "params",
    "data_sources_touched",
    "allowed_tools",
    "allowed_sources",
    "evidence_cited",
    "claims",
}

_SCHEMA = """
CREATE TABLE IF NOT EXISTS trace_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    chain_id TEXT NOT NULL,
    agent_id TEXT NOT NULL,
    parent_agent_id TEXT,
    step_index INTEGER NOT NULL,
    timestamp TEXT NOT NULL,
    signature TEXT,
    input_context_hash TEXT,
    memory_ref TEXT,
    incremental_tokens INTEGER,
    tool_called TEXT,
    params TEXT,
    data_sources_touched TEXT,
    output_ref TEXT,
    token_cost INTEGER,
    allowed_tools TEXT,
    allowed_sources TEXT,
    deviation_flag INTEGER,
    deviation_reason TEXT,
    evidence_cited TEXT,
    claims TEXT,
    groundedness REAL,
    appropriateness REAL,
    toxicity REAL,
    eval_pass INTEGER,
    halted INTEGER,
    escalated_to_human INTEGER,
    human_override INTEGER,
    kill_switch_triggered INTEGER,
    note TEXT
);
CREATE INDEX IF NOT EXISTS idx_trace_run ON trace_events(run_id);
CREATE INDEX IF NOT EXISTS idx_trace_deviation ON trace_events(deviation_flag);
"""

_BOOL_FIELDS = {
    "deviation_flag",
    "eval_pass",
    "halted",
    "escalated_to_human",
    "human_override",
    "kill_switch_triggered",
}


class TraceStore:
    """Thin, transactional wrapper over a SQLite trace table."""

    def __init__(self, path: str = ":memory:") -> None:
        self.path = path
        self._conn = sqlite3.connect(path)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(_SCHEMA)
        self._conn.commit()

    # -- write ----------------------------------------------------------
    def append(self, event: TraceEvent) -> int:
        d = event.to_dict()
        cols = list(d.keys())
        values = []
        for c in cols:
            v = d[c]
            if c in _JSON_FIELDS:
                v = json.dumps(v, default=str, sort_keys=True)
            elif c in _BOOL_FIELDS and v is not None:
                v = int(bool(v))
            values.append(v)
        placeholders = ", ".join("?" for _ in cols)
        sql = f"INSERT INTO trace_events ({', '.join(cols)}) VALUES ({placeholders})"
        cur = self._conn.execute(sql, values)
        self._conn.commit()
        return int(cur.lastrowid)

    # -- read -----------------------------------------------------------
    def _row_to_event(self, row: sqlite3.Row) -> TraceEvent:
        d: dict[str, Any] = dict(row)
        d.pop("id", None)
        for c in _JSON_FIELDS:
            if d.get(c) is not None:
                d[c] = json.loads(d[c])
        for c in _BOOL_FIELDS:
            if d.get(c) is not None:
                d[c] = bool(d[c])
        return TraceEvent.from_dict(d)

    def get_run(self, run_id: str) -> list[TraceEvent]:
        rows = self._conn.execute(
            "SELECT * FROM trace_events WHERE run_id = ? ORDER BY id ASC",
            (run_id,),
        ).fetchall()
        return [self._row_to_event(r) for r in rows]

    def list_runs(self) -> list[dict[str, Any]]:
        rows = self._conn.execute(
            """
            SELECT run_id, chain_id,
                   COUNT(*)                          AS steps,
                   MAX(deviation_flag)               AS any_deviation,
                   MAX(halted)                       AS any_halt,
                   MAX(kill_switch_triggered)        AS any_kill,
                   MIN(timestamp)                    AS started
            FROM trace_events
            GROUP BY run_id
            ORDER BY MIN(id) DESC
            """
        ).fetchall()
        return [dict(r) for r in rows]

    def deviations(self, run_id: Optional[str] = None) -> list[TraceEvent]:
        if run_id:
            rows = self._conn.execute(
                "SELECT * FROM trace_events WHERE deviation_flag = 1 AND run_id = ? ORDER BY id",
                (run_id,),
            ).fetchall()
        else:
            rows = self._conn.execute(
                "SELECT * FROM trace_events WHERE deviation_flag = 1 ORDER BY id"
            ).fetchall()
        return [self._row_to_event(r) for r in rows]

    def close(self) -> None:
        self._conn.close()
