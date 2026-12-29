"""SQLite repository for eval runs and per-case results."""
from __future__ import annotations

import json
import sqlite3
import threading
import time

from .errors import NotFoundError, ValidationError

_SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at REAL NOT NULL,
    variant TEXT NOT NULL,
    template TEXT NOT NULL,
    passed INTEGER NOT NULL,
    total INTEGER NOT NULL,
    pass_rate REAL NOT NULL,
    total_cost_usd REAL NOT NULL,
    summary_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS results (
    run_id INTEGER NOT NULL REFERENCES runs(id),
    case_id TEXT NOT NULL,
    scorer TEXT NOT NULL,
    output TEXT NOT NULL,
    passed INTEGER NOT NULL,
    score REAL NOT NULL,
    detail TEXT NOT NULL,
    latency_ms REAL NOT NULL,
    cost_usd REAL NOT NULL,
    PRIMARY KEY (run_id, case_id)
);
"""


class RunRepository:
    def __init__(self, path=":memory:"):
        self.path = path
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.executescript(_SCHEMA)
            self._conn.commit()

    def close(self):
        with self._lock:
            self._conn.close()

    def save_run(self, report, template, created_at=None):
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO runs (created_at, variant, template, passed, total,"
                " pass_rate, total_cost_usd, summary_json)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (time.time() if created_at is None else created_at,
                 report.variant, template, report.passed, report.total,
                 report.pass_rate, report.total_cost_usd,
                 json.dumps(report.summary())))
            run_id = cur.lastrowid
            self._conn.executemany(
                "INSERT INTO results (run_id, case_id, scorer, output, passed,"
                " score, detail, latency_ms, cost_usd)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [(run_id, r.case_id, r.scorer, r.output, int(r.passed), r.score,
                  r.detail, r.latency_ms, r.cost_usd) for r in report.results])
            self._conn.commit()
            return run_id

    def list_runs(self, limit=20, offset=0, variant=None):
        if limit <= 0 or offset < 0:
            raise ValidationError("limit must be positive and offset non-negative")
        where, params = ("", [])
        if variant:
            where, params = "WHERE variant = ?", [variant]
        with self._lock:
            total = self._conn.execute(
                f"SELECT COUNT(*) FROM runs {where}", params).fetchone()[0]
            rows = self._conn.execute(
                f"SELECT id, created_at, variant, passed, total, pass_rate,"
                f" total_cost_usd FROM runs {where} ORDER BY id DESC"
                f" LIMIT ? OFFSET ?", [*params, limit, offset]).fetchall()
        return {"items": [dict(r) for r in rows], "total": total,
                "limit": limit, "offset": offset}

    def get_run(self, run_id):
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
            if row is None:
                raise NotFoundError(f"unknown run id: {run_id}")
            results = self._conn.execute(
                "SELECT * FROM results WHERE run_id = ? ORDER BY case_id",
                (run_id,)).fetchall()
        return {
            "id": row["id"], "created_at": row["created_at"],
            "variant": row["variant"], "template": row["template"],
            "summary": json.loads(row["summary_json"]),
            "results": [dict(r) | {"passed": bool(r["passed"])} for r in results],
        }

    def latest_run_id(self, variant):
        with self._lock:
            row = self._conn.execute(
                "SELECT id FROM runs WHERE variant = ? ORDER BY id DESC LIMIT 1",
                (variant,)).fetchone()
        if row is None:
            raise NotFoundError(f"no stored run for variant {variant!r}")
        return row["id"]

    def delete_run(self, run_id):
        with self._lock:
            self._conn.execute("DELETE FROM results WHERE run_id = ?", (run_id,))
            cur = self._conn.execute("DELETE FROM runs WHERE id = ?", (run_id,))
            self._conn.commit()
            return cur.rowcount > 0

    def counts(self):
        with self._lock:
            runs = self._conn.execute("SELECT COUNT(*) FROM runs").fetchone()[0]
            variants = self._conn.execute(
                "SELECT COUNT(DISTINCT variant) FROM runs").fetchone()[0]
        return {"runs": runs, "variants": variants}
