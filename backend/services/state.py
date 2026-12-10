"""Farm state service: seeding, reads, and confirmed material updates (versioned)."""
from __future__ import annotations

import sqlite3
from typing import Optional

from backend.memory import db
from backend.schemas.models import FarmState
from backend.services import fixtures


def seed_demo(reset: bool = True) -> dict:
    db.init_db(reset=reset)
    fx = fixtures.demo_farm()
    f = fx["farm"]
    with db.tx() as conn:
        for u in fx["users"]:
            conn.execute("INSERT OR REPLACE INTO users VALUES (?,?,?,?)",
                         (u["user_id"], u["role"], u["token"], db.j(u["farms"])))
        insert_farm(conn, f, owner_id=f["owner_id"])
        ts = fx["demo_date"] + "T06:00:00"
        add_evidence(conn, "WATER-QUOTA-01", f["farm_id"], "water_quota", "Synthetic water-user association quota",
                     ts, "m3", f["water_m3"], "fixture", "confirmed", "planning horizon")
        add_evidence(conn, "LEDGER-01", f["farm_id"], "ledger_balance", "Synthetic farm ledger (confirmed)",
                     ts, "MAD", f["confirmed_cash_mad"], "fixture", "confirmed", "until next ledger entry")
        add_evidence(conn, "RESERVE-01", f["farm_id"], "cash_reserve", "Farmer-set reserve (synthetic)",
                     ts, "MAD", f["reserve_mad"], "fixture", "confirmed", "until changed by farmer")
        add_evidence(conn, "CROP-01", f["farm_id"], "crop_stage", "Farmer record (synthetic)", ts, None,
                     f"{f['crop']} / {f['growth_stage']} / {f['area_ha']} ha", "fixture", "confirmed", "7 days")
        w = fixtures.weather()
        add_evidence(conn, w["evidence_id"], f["farm_id"], "weather", w["source"], w["collected_at"], "mm",
                     f"ET0 total {sum(w['et0_mm_daily']):.1f} mm; rain {w['rain_mm_total']} mm", "recorded fixture",
                     "fixture", "24 h")
        for o in fixtures.offers()["offers"]:
            add_evidence(conn, o["offer_id"], f["farm_id"], "buyer_offer", o["buyer"], o["offered_at"], "MAD/kg",
                         o["price_mad_per_kg"], "synthetic offer", "fixture",
                         f"valid until {o['valid_until']}")
    return get_farm(f["farm_id"]).model_dump()


def insert_farm(conn: sqlite3.Connection, f: dict, owner_id: str) -> None:
    conn.execute(
        "INSERT INTO farms (farm_id, owner_id, name, region, crop, area_ha, growth_stage, water_m3, water_source,"
        " confirmed_cash_mad, reserve_mad, state_version, synthetic, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,1,?)",
        (f["farm_id"], owner_id, f["name"], f["region"], f["crop"], f["area_ha"], f["growth_stage"],
         f.get("water_m3"), f.get("water_source", "shared_quota"), f["confirmed_cash_mad"], f["reserve_mad"], 1,
         db.now()))


def add_evidence(conn: sqlite3.Connection, evidence_id: str, farm_id: Optional[str], kind: str, source: str,
                 collected_at: str, unit: Optional[str], value, provenance: str, status: str,
                 freshness: str, synthetic: bool = True) -> str:
    conn.execute("INSERT OR REPLACE INTO evidence VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                 (evidence_id, farm_id, kind, source, collected_at, unit, str(value), provenance, status,
                  freshness, int(synthetic), db.now()))
    return evidence_id


def get_farm(farm_id: str) -> Optional[FarmState]:
    r = db.row("SELECT * FROM farms WHERE farm_id=?", (farm_id,))
    if not r:
        return None
    r.pop("updated_at", None)
    r["synthetic"] = bool(r["synthetic"])
    return FarmState(**r)


def supersede_older(conn: sqlite3.Connection, farm_id: str, new_version: int, reason: str) -> dict:
    """Invalidate plans made at an older state version and mark their open tasks superseded."""
    old = [r["plan_id"] for r in conn.execute(
        "SELECT plan_id FROM plans WHERE farm_id=? AND state_version<? AND status IN ('proposed','approved')",
        (farm_id, new_version)).fetchall()]
    tasks = 0
    for pid in old:
        conn.execute("UPDATE plans SET status='superseded' WHERE plan_id=?", (pid,))
        tasks += conn.execute("UPDATE tasks SET status='superseded' WHERE plan_id=? AND status='open'",
                              (pid,)).rowcount
    return {"superseded_plans": old, "superseded_tasks": tasks, "reason": reason}


def bump_version(conn: sqlite3.Connection, farm_id: str, reason: str) -> dict:
    conn.execute("UPDATE farms SET state_version=state_version+1, updated_at=? WHERE farm_id=?", (db.now(), farm_id))
    v = conn.execute("SELECT state_version FROM farms WHERE farm_id=?", (farm_id,)).fetchone()[0]
    return {"state_version": v, **supersede_older(conn, farm_id, v, reason)}


def apply_confirmed_water_update(conn: sqlite3.Connection, farm_id: str, new_water_m3: float, source: str,
                                 event_id: str) -> dict:
    old = conn.execute("SELECT water_m3 FROM farms WHERE farm_id=?", (farm_id,)).fetchone()[0]
    conn.execute("UPDATE farms SET water_m3=? WHERE farm_id=?", (new_water_m3, farm_id))
    ev_id = f"WATER-UPDATE-{event_id[-6:]}"
    add_evidence(conn, ev_id, farm_id, "water_quota", source, db.now(), "m3", new_water_m3, "confirmed event",
                 "confirmed", "planning horizon")
    conn.execute("UPDATE evidence SET status='superseded' WHERE farm_id=? AND kind='water_quota' AND evidence_id<>?",
                 (farm_id, ev_id))
    info = bump_version(conn, farm_id, f"confirmed water update {old} -> {new_water_m3} m3")
    return {"old_water_m3": old, "new_water_m3": new_water_m3, "evidence_id": ev_id, **info}


def user_by_token(token: Optional[str]) -> Optional[dict]:
    if not token:
        return None
    u = db.row("SELECT * FROM users WHERE token=?", (token,))
    if u:
        u["farms"] = db.unj(u.pop("farms_json"))
    return u
