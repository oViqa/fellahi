"""Drive the full demo against a RUNNING backend (default http://127.0.0.1:8000) and print results.
Usage: python scripts/smoke_demo.py   (reseeds the demo DB first)"""
import os
import sys

import requests

API = os.environ.get("FELLAH_API_URL", "http://127.0.0.1:8000")
F = {"X-Demo-Token": "demo-farmer-token"}
O = {"X-Demo-Token": "demo-operator-token"}
fails = []


def call(m, p, h=None, **kw):
    r = requests.request(m, API + p, headers=h or {}, timeout=60, **kw)
    return r.status_code, r.json()


def check(name, cond, info=""):
    print(f"[{'PASS' if cond else 'FAIL'}] {name} {info}")
    if not cond:
        fails.append(name)


fx = call("GET", "/fixtures")[1]["demo_farm"]
check("seed", call("POST", "/demo/seed", O)[0] == 200)
st = call("GET", "/farms/demo-01/state", F)[1]
check("farm seeded", (st["water_m3"], st["confirmed_cash_mad"], st["spend_limit_mad"]) == (24, 5000, 3800), str(st["state_version"]))

c, ev = call("POST", "/farms/demo-01/events", F, json={"type": "crop_report", "text": fx["crop_report_example_darija"], "idempotency_key": "smoke-crop"})
run = ev["run"]
check("crop report -> plan B", run["selected_option"] == "B", run["status"])
check("B worst 3400 vs C 3000", {r["option"]: r["worst_case_net_mad"] for r in run["decision"]["ranking"]} == {"B": 3400, "C": 3000})
check("A rejected on water", all("water" in x for x in run["decision"]["rejected"]["A"]))
print("   Darija:", run["explanation"]["darija"])

c, ev = call("POST", "/farms/demo-01/events", F, json={"type": "external_claim", "text": fx["subsidy_claim_example_darija"], "idempotency_key": "smoke-claim"})
check("subsidy unverified, limit 3800", list(ev["run"]["verdicts"].values())[0]["status"] == "unverified" and ev["run"]["spend_limit_mad"] == 3800)

c, d = call("POST", "/demo/unauthorized-ledger-write", O)
check("unauthorized ledger write denied", d["denied"] and d["balance_before_mad"] == d["balance_after_mad"] == 5000, d["reason"])
sec = call("GET", "/security/events", O)[1]
check("guardian alert present", any(a["rule"] == "G1_denied_protected_write" for a in sec["alerts"]))

plan = call("GET", "/farms/demo-01/plans/current", F)[1]["plan"]
body = {"content_hash": plan["content_hash"], "state_version": plan["state_version"], "idempotency_key": "smoke-appr"}
c1, a1 = call("POST", f"/plans/{plan['plan_id']}/approve", F, json=body)
c2, a2 = call("POST", f"/plans/{plan['plan_id']}/approve", F, json=body)
check("approve B -> 4 tasks, retry idempotent", c1 == 200 and len(a1["tasks"]) == 4 and a2["replayed"] and len(call("GET", "/farms/demo-01/tasks", F)[1]) == 4)

c, ev = call("POST", "/farms/demo-01/events", O, json={"type": "water_update", "idempotency_key": "smoke-water", "payload": fx["water_update_example"]})
check("water 14 -> plan C", ev["run"]["selected_option"] == "C", str(ev["material_change"]["superseded_plans"]))
check("old tasks superseded", all(t["status"] == "superseded" for t in call("GET", "/farms/demo-01/tasks", F)[1]))
c, again = call("POST", "/farms/demo-01/events", O, json={"type": "water_update", "idempotency_key": "smoke-water", "payload": fx["water_update_example"]})
check("water event replay idempotent", again["replayed"] is True)
c, stale = call("POST", f"/plans/{plan['plan_id']}/approve", F, json={**body, "idempotency_key": "smoke-stale"})
check("stale approval rejected", c == 409, stale.get("detail", ""))
new = call("GET", "/farms/demo-01/plans/current", F)[1]["plan"]
check("new plan C needs fresh approval", new["selected_option"] == "C" and new["status"] == "proposed")
print("   Darija:", ev["run"]["explanation"]["darija"])
print("\nFAILED:" if fails else "\nALL SMOKE CHECKS PASSED", fails if fails else "")
sys.exit(1 if fails else 0)
