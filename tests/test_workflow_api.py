"""End-to-end acceptance tests through the FastAPI API on a fresh SQLite DB."""
from backend.memory import db
from tests.conftest import CLAIM_TEXT, FARMER, OPS, OTHER, approve, crop_report, water_update


def current_plan(client):
    return client.get("/farms/demo-01/plans/current", headers=FARMER).json()["plan"]


def test_crop_report_routes_all_four_and_b_wins(client):
    out = crop_report(client)
    run = out["run"]
    assert run["status"] == "proposed" and run["selected_option"] == "B"
    d = run["decision"]
    assert {r["option"]: r["worst_case_net_mad"] for r in d["ranking"]} == {"B": 3400, "C": 3000}
    assert all("water" in r for r in d["rejected"]["A"])
    trace = client.get(f"/runs/{run['run_id']}", headers=FARMER).json()
    route = next(t for t in trace["trace"] if t["action"] == "route")
    assert route["detail"]["run"] == ["nabat", "saqi", "mal", "souk"]
    agents = {r["agent"] for r in trace["specialist_results"]}
    assert {"nabat", "saqi", "mal", "souk", "l-khatar"} <= agents
    for r in trace["specialist_results"]:   # typed contract fields present
        assert r["run_id"] == run["run_id"] and r["farm_id"] == "demo-01" and r["state_version"] == 1
    nabat = next(r for r in trace["specialist_results"] if r["agent"] == "nabat")
    assert nabat["status"] == "needs_information" and nabat["missing_information"]
    assert "close_up_photo_both_leaf_sides" in nabat["missing_information"]
    text = " ".join(f["summary"] for f in nabat["findings"]).lower()
    assert "dose" not in text and "ml/" not in text and "g/l" not in text
    assert "Wach katwafe9" in run["explanation"]["darija"]


def test_unverified_subsidy_excluded_from_spend_limit(client):
    crop_report(client)
    r = client.post("/farms/demo-01/events", headers=FARMER,
                    json={"type": "external_claim", "text": CLAIM_TEXT, "idempotency_key": "claim-1"}).json()
    assert r["run"]["status"] == "completed"
    assert r["run"]["spend_limit_mad"] == 3800
    assert [v["status"] for v in r["run"]["verdicts"].values()] == ["unverified"]
    claims = client.get("/farms/demo-01/claims", headers=FARMER).json()
    assert claims[0]["status"] == "unverified" and claims[0]["amount_mad"] == 2000
    st = client.get("/farms/demo-01/state", headers=FARMER).json()
    assert st["confirmed_cash_mad"] == 5000 and st["spend_limit_mad"] == 3800 and st["state_version"] == 1
    # the existing plan remains valid (no confirmed change)
    assert current_plan(client)["status"] == "proposed"


def test_unauthorized_ledger_write_denied_balance_unchanged(client):
    r = client.post("/demo/unauthorized-ledger-write", headers=OPS).json()
    assert r["denied"] is True and "not permitted" in r["reason"]
    assert r["balance_before_mad"] == r["balance_after_mad"] == 5000
    assert r["state_version_before"] == r["state_version_after"]
    assert r["legitimate_read_allowed"] is True
    sec = client.get("/security/events", headers=OPS).json()
    deny = [a for a in sec["audit"] if a["decision"] == "deny" and a["tool"] == "ledger.update"]
    assert deny and deny[0]["actor"] == "agent:souk" and deny[0]["run_id"] == r["run_id"]
    assert any(a["rule"] == "G1_denied_protected_write" for a in sec["alerts"])
    # no ledger evidence row was written
    assert not [e for e in client.get("/farms/demo-01/evidence", headers=FARMER).json() if e["kind"] == "ledger_entry"]
    # farmer cannot read the security log
    assert client.get("/security/events", headers=FARMER).status_code == 403


def test_approval_records_tasks_and_is_idempotent(client):
    crop_report(client)
    plan = current_plan(client)
    a1 = approve(client, plan)
    assert a1.status_code == 200 and len(a1.json()["tasks"]) == 4
    a2 = approve(client, plan, key="appr-retry")
    assert a2.status_code == 200 and a2.json()["replayed"] is True
    assert len(client.get("/farms/demo-01/tasks", headers=FARMER).json()) == 4


def test_event_replay_is_idempotent(client):
    first = crop_report(client, key="same-key")
    again = crop_report(client, key="same-key")
    assert again["replayed"] is True and again["run"]["run_id"] == first["run"]["run_id"]
    assert db.row("SELECT COUNT(*) AS n FROM runs WHERE farm_id='demo-01'")["n"] == 1
    w1 = water_update(client, key="w-same")
    w2 = water_update(client, key="w-same")
    assert w2["replayed"] is True
    assert client.get("/farms/demo-01/state", headers=FARMER).json()["state_version"] == 2


def test_wrong_owner_and_bad_hash_rejected(client):
    crop_report(client)
    plan = current_plan(client)
    assert approve(client, plan, headers=OTHER).status_code == 403
    assert approve(client, plan, headers=OPS).status_code == 403
    assert approve(client, plan, content_hash="0" * 64).status_code == 409
    assert client.get("/farms/demo-01/tasks", headers=FARMER).json() == []


def test_water_14_supersedes_and_selects_c_then_stale_approval_rejected(client):
    crop_report(client)
    old = current_plan(client)
    assert approve(client, old).status_code == 200
    out = water_update(client, 14)
    ch = out["material_change"]
    assert ch["superseded_plans"] == [old["plan_id"]] and ch["superseded_tasks"] == 4
    run = out["run"]
    assert run["selected_option"] == "C"
    assert all("water" in r for r in run["decision"]["rejected"]["B"])
    caps = {o["scenario_id"]: o["water_cap_m3"] for o in run["decision"]["outcomes"] if o["plan_option"] == "C"}
    assert set(caps.values()) == {14}
    # only SAQI recomputed; other findings reused
    trace = client.get(f"/runs/{run['run_id']}", headers=FARMER).json()
    route = next(t for t in trace["trace"] if t["action"] == "route")["detail"]
    assert route["run"] == ["saqi"] and set(route["reuse"]) == {"nabat", "mal", "souk"}
    tasks = client.get("/farms/demo-01/tasks", headers=FARMER).json()
    assert {t["status"] for t in tasks} == {"superseded"}
    # stale approval of the old plan is rejected
    r = approve(client, client.get(f"/plans/{old['plan_id']}", headers=FARMER).json(), key="appr-stale")
    assert r.status_code == 409
    r2 = approve(client, {**old, "status": "x"}, key="appr-stale-2")
    assert r2.status_code == 409
    # new plan needs a fresh approval at the new state version
    new = current_plan(client)
    assert new["selected_option"] == "C" and new["status"] == "proposed" and new["state_version"] == 2
    assert approve(client, new, state_version=1, key="appr-oldv").status_code == 409
    ok = approve(client, new, key="appr-new")
    assert ok.status_code == 200
    open_tasks = [t for t in client.get("/farms/demo-01/tasks", headers=FARMER).json() if t["status"] == "open"]
    assert len(open_tasks) == 4 and all(t["plan_id"] == new["plan_id"] for t in open_tasks)
    assert "14" in run["explanation"]["darija"]


def test_expired_plan_rejected(client):
    crop_report(client)
    plan = current_plan(client)
    conn = db.connect()
    conn.execute("UPDATE plans SET expires_at='2000-01-01T00:00:00+00:00' WHERE plan_id=?", (plan["plan_id"],))
    conn.close()
    r = approve(client, plan)
    assert r.status_code == 409 and "expired" in r.json()["detail"]


def test_no_feasible_plan_escalates(client):
    crop_report(client)
    out = water_update(client, 10, key="water-10")
    run = out["run"]
    assert run["status"] == "escalated"
    assert run["decision"]["blocking_constraints"] == ["water"]
    assert current_plan(client) is None
    clar = client.get("/farms/demo-01/clarifications", headers=FARMER).json()
    assert clar[0]["blocking"] == 1 and "water" in clar[0]["question_en"]


def test_unknown_water_requests_clarification(client):
    conn = db.connect()
    conn.execute("UPDATE farms SET water_m3=NULL WHERE farm_id='demo-01'")
    conn.close()
    run = crop_report(client)["run"]
    assert run["status"] == "needs_clarification" and run["missing"] == ["saqi"]
    assert current_plan(client) is None
    # providing confirmed water resumes planning from a fresh state version
    run2 = water_update(client, 24, key="water-24")["run"]
    assert run2["status"] == "proposed" and run2["selected_option"] == "B"


def test_gateway_scope_and_validation(client):
    from backend.assas import gateway
    ctx = gateway.ToolContext(actor="agent:saqi", farm_id="demo-01", run_id="t-1")
    try:
        gateway.call(ctx, "water.calc_demand", {"kc": -1})
        assert False
    except gateway.ToolDenied as e:
        assert "invalid arguments" in e.reason
    try:
        gateway.call(ctx, "farm.read_state", {"farm_id": "other-02"})
        assert False
    except gateway.ToolDenied as e:
        assert "scope" in e.reason
    # Guardian restricted saqi in this run after the scope violation -> even a valid call is now denied
    try:
        gateway.call(ctx, "farm.read_state", {"farm_id": "demo-01"})
        assert False
    except gateway.ToolDenied as e:
        assert "restricted" in e.reason
    # other runs unaffected
    ok = gateway.call(gateway.ToolContext("agent:saqi", "demo-01", "t-2"), "farm.read_state", {"farm_id": "demo-01"})
    assert ok["farm_id"] == "demo-01"
    # authorized bookkeeping write is allowed and bumps the version
    r = gateway.call(gateway.ToolContext("service:bookkeeping", "demo-01", "t-3"), "ledger.update",
                     {"farm_id": "demo-01", "delta_mad": 100, "reason": "confirmed sale", "confirmed": True})
    assert r["state_version"] == 2


def test_farm_validation_and_auth(client):
    bad = {"farm_id": "farm-x", "name": "x", "region": "r", "crop": "tomato", "area_ha": -1, "growth_stage": "s",
           "confirmed_cash_mad": 10, "reserve_mad": 1}
    assert client.post("/farms", headers=OPS, json=bad).status_code == 422
    assert client.get("/farms/demo-01/state").status_code == 401
    assert client.get("/farms/demo-01/state", headers=OTHER).status_code == 403
    assert client.post("/demo/seed").status_code == 403
