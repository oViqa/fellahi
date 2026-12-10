"""SQLite persistence. All writes go through backend services; agents never touch this module."""
from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Iterator, Optional

from backend import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
  user_id TEXT PRIMARY KEY, role TEXT NOT NULL, token TEXT UNIQUE NOT NULL, farms_json TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS farms (
  farm_id TEXT PRIMARY KEY, owner_id TEXT NOT NULL, name TEXT, region TEXT, crop TEXT,
  area_ha REAL NOT NULL, growth_stage TEXT, water_m3 REAL, water_source TEXT,
  confirmed_cash_mad REAL NOT NULL, reserve_mad REAL NOT NULL, state_version INTEGER NOT NULL,
  synthetic INTEGER NOT NULL DEFAULT 1, updated_at TEXT);
CREATE TABLE IF NOT EXISTS evidence (
  evidence_id TEXT PRIMARY KEY, farm_id TEXT, kind TEXT, source TEXT, collected_at TEXT, unit TEXT,
  value TEXT, provenance TEXT, status TEXT, freshness TEXT, synthetic INTEGER, created_at TEXT);
CREATE TABLE IF NOT EXISTS events (
  event_id TEXT PRIMARY KEY, farm_id TEXT NOT NULL, idempotency_key TEXT NOT NULL, type TEXT NOT NULL,
  text TEXT, payload_json TEXT, actor TEXT, status TEXT, run_id TEXT, created_at TEXT,
  UNIQUE(farm_id, idempotency_key));
CREATE TABLE IF NOT EXISTS runs (
  run_id TEXT PRIMARY KEY, farm_id TEXT, event_id TEXT, status TEXT, state TEXT,
  state_version_start INTEGER, state_version_end INTEGER, mode TEXT, plan_id TEXT,
  clarification_rounds INTEGER DEFAULT 0, summary_json TEXT, created_at TEXT, finished_at TEXT);
CREATE TABLE IF NOT EXISTS run_trace (
  id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT, seq INTEGER, state TEXT, actor TEXT,
  action TEXT, detail_json TEXT, ts TEXT);
CREATE TABLE IF NOT EXISTS specialist_results (
  result_id TEXT PRIMARY KEY, run_id TEXT, farm_id TEXT, agent TEXT, state_version INTEGER,
  status TEXT, body_json TEXT, input_fingerprint TEXT, reused_from_run TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS plans (
  plan_id TEXT PRIMARY KEY, farm_id TEXT, version INTEGER, state_version INTEGER, run_id TEXT,
  selected_option TEXT, content_json TEXT, content_hash TEXT, status TEXT, created_at TEXT,
  expires_at TEXT, explanation_json TEXT, UNIQUE(farm_id, version));
CREATE TABLE IF NOT EXISTS approvals (
  approval_id TEXT PRIMARY KEY, plan_id TEXT, farm_id TEXT, approver_id TEXT, content_hash TEXT,
  state_version INTEGER, idempotency_key TEXT, created_at TEXT, UNIQUE(plan_id));
CREATE TABLE IF NOT EXISTS tasks (
  task_id TEXT PRIMARY KEY, farm_id TEXT, plan_id TEXT, seq INTEGER, type TEXT, title TEXT,
  title_en TEXT, status TEXT, created_at TEXT, UNIQUE(plan_id, seq));
CREATE TABLE IF NOT EXISTS tool_audit (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, run_id TEXT, actor TEXT, tool TEXT, farm_id TEXT,
  decision TEXT, reason TEXT, args_sanitized_json TEXT);
CREATE TABLE IF NOT EXISTS guardian_alerts (
  alert_id TEXT PRIMARY KEY, ts TEXT, run_id TEXT, actor TEXT, tool TEXT, rule TEXT, severity TEXT,
  message TEXT, containment TEXT, audit_id INTEGER);
CREATE TABLE IF NOT EXISTS guardian_restrictions (
  actor TEXT, run_id TEXT, reason TEXT, ts TEXT, PRIMARY KEY(actor, run_id));
CREATE TABLE IF NOT EXISTS external_claims (
  claim_id TEXT PRIMARY KEY, farm_id TEXT, run_id TEXT, text TEXT, programme TEXT, amount_mad REAL,
  status TEXT, evidence_ids_json TEXT, reasons_json TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS clarifications (
  clarification_id TEXT PRIMARY KEY, run_id TEXT, farm_id TEXT, agent TEXT, question_darija TEXT,
  question_en TEXT, blocking INTEGER, status TEXT, created_at TEXT);
"""


def now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def new_id(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:10]}"


def connect(path: Optional[str] = None) -> sqlite3.Connection:
    conn = sqlite3.connect(path or config.db_path(), timeout=10, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=10000")
    return conn


@contextmanager
def tx(path: Optional[str] = None) -> Iterator[sqlite3.Connection]:
    """Explicit write transaction (BEGIN IMMEDIATE ... COMMIT / ROLLBACK)."""
    conn = connect(path)
    try:
        conn.execute("BEGIN IMMEDIATE")
        yield conn
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    finally:
        conn.close()


def init_db(reset: bool = False) -> None:
    conn = connect()
    try:
        if reset:
            tables = [r[0] for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
            for t in tables:
                conn.execute(f"DROP TABLE IF EXISTS {t}")
        conn.executescript(SCHEMA)
    finally:
        conn.close()


def rows(sql: str, params: tuple = ()) -> list[dict]:
    conn = connect()
    try:
        return [dict(r) for r in conn.execute(sql, params).fetchall()]
    finally:
        conn.close()


def row(sql: str, params: tuple = ()) -> Optional[dict]:
    r = rows(sql, params)
    return r[0] if r else None


def j(v: Any) -> str:
    return json.dumps(v, ensure_ascii=False, sort_keys=True, default=str)


def unj(s: Optional[str]) -> Any:
    return json.loads(s) if s else None
