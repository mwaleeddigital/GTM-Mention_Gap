"""SQLite store for audits, accounts, campaigns and results."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS answers (category TEXT, engine TEXT, prompt TEXT, text TEXT, citations TEXT,
    PRIMARY KEY (category, engine, prompt));
CREATE TABLE IF NOT EXISTS mentions (category TEXT, engine TEXT, prompt TEXT, domain TEXT,
    mentioned INTEGER, position INTEGER, cited INTEGER);
CREATE TABLE IF NOT EXISTS visibility (domain TEXT PRIMARY KEY, name TEXT, category TEXT, answers INTEGER,
    mentions INTEGER, coverage REAL, cited_rate REAL, avg_position REAL, by_engine TEXT,
    top_competitor TEXT, top_competitor_domain TEXT, top_competitor_coverage REAL, gap REAL);
CREATE TABLE IF NOT EXISTS citation_sources (category TEXT, source TEXT, kind TEXT, n INTEGER);
CREATE TABLE IF NOT EXISTS accounts (domain TEXT PRIMARY KEY, name TEXT, category TEXT, segment TEXT,
    revenue_musd REAL, stage TEXT, country TEXT, qualified INTEGER, disqualified TEXT, fit REAL, pain REAL,
    trigger_score REAL, priority REAL, tier TEXT, plan TEXT, acv REAL, triggers TEXT, top_trigger TEXT,
    coverage REAL, gap REAL, top_competitor TEXT);
CREATE TABLE IF NOT EXISTS touches (domain TEXT, arm TEXT, tier TEXT, channel TEXT, step INTEGER, subject TEXT,
    body TEXT);
CREATE TABLE IF NOT EXISTS outcomes (domain TEXT, arm TEXT, tier TEXT, channel TEXT, top_trigger TEXT,
    category TEXT, qualified INTEGER, replied INTEGER, meeting INTEGER, opportunity INTEGER, pipeline REAL);
CREATE TABLE IF NOT EXISTS runs (kind TEXT, run_at TEXT, stats TEXT);
"""


class Store:
    def __init__(self, path: str):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)

    def insert(self, table: str, rows: list[dict], replace: bool = True) -> None:
        if not rows:
            return
        cols = list(rows[0])
        verb = "INSERT OR REPLACE" if replace else "INSERT"
        self.db.executemany(
            f"{verb} INTO {table} ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
            [tuple(json.dumps(r[c]) if isinstance(r[c], (list, dict)) else r[c] for c in cols) for r in rows])

    def clear(self, *tables: str, where: str = "", params: tuple = ()) -> None:
        for t in tables:
            self.db.execute(f"DELETE FROM {t} {where}", params)

    def query(self, sql: str, params: tuple = ()) -> list[dict]:
        return [dict(r) for r in self.db.execute(sql, params).fetchall()]

    def log_run(self, kind: str, stats: dict) -> None:
        from datetime import datetime, timezone

        self.db.execute("INSERT INTO runs VALUES (?, ?, ?)",
                        (kind, datetime.now(timezone.utc).isoformat(timespec="seconds"), json.dumps(stats)))

    def last_run(self, kind: str) -> dict:
        row = self.db.execute("SELECT stats FROM runs WHERE kind = ? ORDER BY rowid DESC LIMIT 1", (kind,)).fetchone()
        return json.loads(row["stats"]) if row else {}

    def commit(self) -> None:
        self.db.commit()
