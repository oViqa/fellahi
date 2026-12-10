"""Event intake: idempotency, observation/claim recording, confirmed material changes, then a run."""
from __future__ import annotations

import sqlite3

from backend.memory import db
from backend.orchestration.m3allem import M3allem
from backend.schemas.models import EventIn, WaterUpdatePayload
from backend.services import state


class EventError(Exception):
    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status, self.detail = status, detail


def _existing(farm_id: str, key: str) -> dict | None:
    ev = db.row("SELECT * FROM events WHERE farm_id=? AND idempotency_key=?", (farm_id, key))
    if not ev:
        return None
    run = db.row("SELECT run_id, status, state, plan_id, summary_json FROM runs WHERE run_id=?", (ev["run_id"],)) if ev["run_id"] else None
    summary = db.unj(run.pop("summary_json")) if run else {}
    return {"replayed": True, "event_id": ev["event_id"], "type": ev["type"],
            "run": {**(run or {}), **(summary or {})}}


def submit(farm_id: str, user: dict, body: EventIn) -> dict:
    if farm_id not in user["farms"]:
        raise EventError(403, "farm outside the caller's scope")
    if state.get_farm(farm_id) is None:
        raise EventError(404, "unknown farm")
    prior = _existing(farm_id, body.idempotency_key)
    if prior:
        return prior
    if body.type in ("crop_report", "observation", "external_claim") and not (body.text or "").strip():
        raise EventError(422, "text is required for this event type")
    water = None
    if body.type == "water_update":
        try:
            water = WaterUpdatePayload(**body.payload)
        except Exception as e:
            raise EventError(422, f"invalid water update: {e}")

    event_id = db.new_id("evt")
    change = None
    try:
        with db.tx() as conn:
            conn.execute("INSERT INTO events VALUES (?,?,?,?,?,?,?,?,?,?)",
                         (event_id, farm_id, body.idempotency_key, body.type, body.text, db.j(body.payload),
                          user["user_id"], "received", None, db.now()))
            if body.type in ("crop_report", "observation"):
                state.add_evidence(conn, f"OBS-{event_id[-8:]}", farm_id, "observation", f"farmer {user['user_id']} (Darija text)",
                                   db.now(), None, body.text, "farmer report", "reported_unverified", "7 days")
            elif body.type == "external_claim":
                cid = f"CLAIM-{event_id[-8:]}"
                from backend.assas.investigator import parse_claim
                p = parse_claim(body.text)
                conn.execute("INSERT INTO external_claims VALUES (?,?,?,?,?,?,?,?,?,?)",
                             (cid, farm_id, None, body.text, p["programme"], p["amount_mad"], "pending", "[]", "[]", db.now()))
                state.add_evidence(conn, cid, farm_id, "external_claim", "forwarded message (untrusted)", db.now(), "MAD",
                                   p["amount_mad"], "external, unverified", "pending", "until verified")
            elif body.type == "water_update":
                change = state.apply_confirmed_water_update(conn, farm_id, water.new_water_m3, water.source, event_id)
    except sqlite3.IntegrityError:
        prior = _existing(farm_id, body.idempotency_key)
        if prior:
            return prior
        raise

    event = {"event_id": event_id, "farm_id": farm_id, "type": body.type}
    run = M3allem().handle(event, change)
    conn = db.connect()
    try:
        conn.execute("UPDATE events SET status='processed', run_id=? WHERE event_id=?", (run["run_id"], event_id))
    finally:
        conn.close()
    return {"replayed": False, "event_id": event_id, "type": body.type, "material_change": change, "run": run}
