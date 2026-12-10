"""FELLAH AI API (FastAPI). Identity is bound server-side from the X-Demo-Token header."""
from __future__ import annotations

from contextlib import asynccontextmanager
from typing import Optional

from fastapi import Depends, FastAPI, Header, HTTPException

from backend.agents import llm
from backend.memory import db
from backend.schemas.models import ApprovalIn, EventIn, FarmCreate
from backend.services import approvals, demo, events, fixtures, state, tools

@asynccontextmanager
async def lifespan(_app):
    db.init_db(reset=False)
    yield


app = FastAPI(title="FELLAH AI MVP", version="0.1.0", lifespan=lifespan,
              description="Synthetic demo. Decision support only: no payments, pump commands or chemical advice.")


def current_user(x_demo_token: Optional[str] = Header(default=None)) -> dict:
    u = state.user_by_token(x_demo_token)
    if not u:
        raise HTTPException(401, "missing or unknown X-Demo-Token")
    return u


def operator(user: dict = Depends(current_user)) -> dict:
    if user["role"] != "operator":
        raise HTTPException(403, "operator (Mission Control) role required")
    return user


def scoped(farm_id: str, user: dict) -> None:
    if farm_id not in user["farms"]:
        raise HTTPException(403, "farm outside the caller's scope")
    if state.get_farm(farm_id) is None:
        raise HTTPException(404, "unknown farm")


# ------------------------------------------------------------------ system / demo
@app.get("/health")
def health() -> dict:
    return {"ok": True, **llm.status()}


@app.post("/demo/seed")
def seed(x_demo_token: Optional[str] = Header(default=None)) -> dict:
    """Sandbox only: reset the SQLite DB and load the synthetic fixture.
    No token is needed on a fresh DB; once seeded, only the operator may reset."""
    if db.row("SELECT COUNT(*) AS n FROM users")["n"] > 0:
        u = state.user_by_token(x_demo_token)
        if not u or u["role"] != "operator":
            raise HTTPException(403, "operator token required to reset an existing demo database")
    farm = state.seed_demo(reset=True)
    return {"seeded": True, "farm": farm, "label": fixtures.demo_farm()["_label"]}


@app.get("/system/status")
def system_status() -> dict:
    return {**llm.status(), "tools": tools.tool_catalog(), "synthetic_data": True}


@app.get("/fixtures")
def fixture_inputs() -> dict:
    return fixtures.all_fixture_inputs()


@app.post("/demo/unauthorized-ledger-write")
def unauthorized(user: dict = Depends(operator)) -> dict:
    return demo.unauthorized_ledger_write("demo-01")


# ------------------------------------------------------------------ farms
@app.post("/farms", status_code=201)
def create_farm(body: FarmCreate, user: dict = Depends(operator)) -> dict:
    if body.reserve_mad > body.confirmed_cash_mad:
        raise HTTPException(422, "reserve cannot exceed confirmed cash")
    if state.get_farm(body.farm_id):
        raise HTTPException(409, "farm exists")
    with db.tx() as conn:
        state.insert_farm(conn, body.model_dump(), owner_id=user["user_id"])
    return state.get_farm(body.farm_id).model_dump()


@app.get("/farms/{farm_id}/state")
def farm_state(farm_id: str, user: dict = Depends(current_user)) -> dict:
    scoped(farm_id, user)
    f = state.get_farm(farm_id)
    return {**f.model_dump(), "spend_limit_mad": max(0.0, f.confirmed_cash_mad - f.reserve_mad)}


@app.post("/farms/{farm_id}/events")
def post_event(farm_id: str, body: EventIn, user: dict = Depends(current_user)) -> dict:
    try:
        return events.submit(farm_id, user, body)
    except events.EventError as e:
        raise HTTPException(e.status, e.detail)


@app.get("/farms/{farm_id}/runs")
def list_runs(farm_id: str, user: dict = Depends(current_user)) -> list[dict]:
    scoped(farm_id, user)
    return db.rows("SELECT run_id, event_id, status, state, state_version_start, state_version_end, mode, plan_id,"
                   " created_at FROM runs WHERE farm_id=? ORDER BY created_at DESC, rowid DESC", (farm_id,))


@app.get("/runs/{run_id}")
def get_run(run_id: str, user: dict = Depends(current_user)) -> dict:
    run = db.row("SELECT * FROM runs WHERE run_id=?", (run_id,))
    if not run:
        raise HTTPException(404, "unknown run")
    scoped(run["farm_id"], user)
    run["summary"] = db.unj(run.pop("summary_json"))
    trace = db.rows("SELECT seq, state, actor, action, detail_json, ts FROM run_trace WHERE run_id=? ORDER BY seq", (run_id,))
    for t in trace:
        t["detail"] = db.unj(t.pop("detail_json"))
    results = [db.unj(r["body_json"]) for r in db.rows(
        "SELECT body_json FROM specialist_results WHERE run_id=? ORDER BY rowid", (run_id,))]
    return {"run": run, "trace": trace, "specialist_results": results}


# ------------------------------------------------------------------ plans / approvals / tasks
def _plan_out(p: dict) -> dict:
    p["content"] = db.unj(p.pop("content_json"))
    p["explanation"] = db.unj(p.pop("explanation_json"))
    return p


@app.get("/farms/{farm_id}/plans")
def list_plans(farm_id: str, user: dict = Depends(current_user)) -> list[dict]:
    scoped(farm_id, user)
    return [_plan_out(p) for p in db.rows("SELECT * FROM plans WHERE farm_id=? ORDER BY version DESC", (farm_id,))]


@app.get("/farms/{farm_id}/plans/current")
def current_plan(farm_id: str, user: dict = Depends(current_user)) -> dict:
    scoped(farm_id, user)
    p = db.row("SELECT * FROM plans WHERE farm_id=? AND status IN ('proposed','approved') ORDER BY version DESC LIMIT 1",
               (farm_id,))
    return {"plan": _plan_out(p) if p else None}


@app.get("/plans/{plan_id}")
def get_plan(plan_id: str, user: dict = Depends(current_user)) -> dict:
    p = db.row("SELECT * FROM plans WHERE plan_id=?", (plan_id,))
    if not p:
        raise HTTPException(404, "unknown plan")
    scoped(p["farm_id"], user)
    return _plan_out(p)


@app.post("/plans/{plan_id}/approve")
def approve(plan_id: str, body: ApprovalIn, user: dict = Depends(current_user)) -> dict:
    try:
        return approvals.approve(plan_id, user, body)
    except approvals.ApprovalError as e:
        raise HTTPException(e.status, e.detail)


@app.get("/farms/{farm_id}/tasks")
def list_tasks(farm_id: str, user: dict = Depends(current_user)) -> list[dict]:
    scoped(farm_id, user)
    return db.rows("SELECT * FROM tasks WHERE farm_id=? ORDER BY created_at, plan_id, seq", (farm_id,))


@app.get("/farms/{farm_id}/evidence")
def list_evidence(farm_id: str, user: dict = Depends(current_user)) -> list[dict]:
    scoped(farm_id, user)
    return db.rows("SELECT * FROM evidence WHERE farm_id=? ORDER BY created_at, evidence_id", (farm_id,))


@app.get("/farms/{farm_id}/claims")
def list_claims(farm_id: str, user: dict = Depends(current_user)) -> list[dict]:
    scoped(farm_id, user)
    out = db.rows("SELECT * FROM external_claims WHERE farm_id=? ORDER BY created_at", (farm_id,))
    for c in out:
        c["evidence_ids"] = db.unj(c.pop("evidence_ids_json"))
        c["reasons"] = db.unj(c.pop("reasons_json"))
    return out


@app.get("/farms/{farm_id}/clarifications")
def list_clarifications(farm_id: str, user: dict = Depends(current_user)) -> list[dict]:
    scoped(farm_id, user)
    return db.rows("SELECT * FROM clarifications WHERE farm_id=? ORDER BY created_at DESC, rowid DESC", (farm_id,))


@app.get("/security/events")
def security_events(user: dict = Depends(operator)) -> dict:
    return {
        "audit": db.rows("SELECT * FROM tool_audit ORDER BY id DESC LIMIT 300"),
        "alerts": db.rows("SELECT * FROM guardian_alerts ORDER BY ts DESC, rowid DESC"),
        "restrictions": db.rows("SELECT * FROM guardian_restrictions ORDER BY ts DESC"),
    }
