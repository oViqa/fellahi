"""FELLAH AI - Streamlit UI. Presentation only: every value shown comes from the FastAPI backend."""
from __future__ import annotations

import json
import os
import uuid

import pandas as pd
import requests
import streamlit as st

API = os.environ.get("FELLAH_API_URL", "http://127.0.0.1:8000")
FARM = "demo-01"
FARMER = {"X-Demo-Token": "demo-farmer-token"}
OPS = {"X-Demo-Token": "demo-operator-token"}

st.set_page_config(page_title="FELLAH AI", page_icon="🍅", layout="wide")


def api(method: str, path: str, headers=None, **kw):
    try:
        r = requests.request(method, API + path, headers=headers or {}, timeout=60, **kw)
    except requests.RequestException as e:
        st.error(f"Backend not reachable at {API}: {e}")
        st.stop()
    try:
        body = r.json()
    except ValueError:
        body = {"detail": r.text}
    return r.status_code, body


def show_result(code: int, body) -> None:
    if code >= 400:
        st.error(f"HTTP {code}: {body.get('detail') if isinstance(body, dict) else body}")


# ------------------------------------------------------------------ header
health_code, health = api("GET", "/health")
mode = health.get("mode", "?")
st.title("🍅 FELLAH AI")
c1, c2, c3 = st.columns([2, 2, 3])
c1.markdown("**:orange-background[SYNTHETIC DATA]** demo farm near Tétouan")
c2.markdown(f"**Reasoning mode:** :blue-background[{'LLM: ' + str(health.get('model')) if mode == 'llm' else 'local rules (no LLM)'}]")
c3.caption("Decision support only. No payments, pump commands, binding sales or chemical dosages.")

view = st.sidebar.radio("View", ["👨‍🌾 Farmer", "🛰️ Mission Control"])
st.sidebar.caption(f"API: {API}")

code, farm = api("GET", f"/farms/{FARM}/state", FARMER)
if code == 401 or code == 404 or code >= 500:
    st.warning("No demo data yet. Open Mission Control and click **1 · Seed scenario**.")
    if view.startswith("👨"):
        st.stop()
    farm = None


def farm_summary(f: dict) -> None:
    a, b, c, d, e = st.columns(5)
    a.metric("Water (confirmed)", f"{f['water_m3']:g} m³" if f["water_m3"] is not None else "unknown")
    b.metric("Confirmed cash", f"{f['confirmed_cash_mad']:,.0f} MAD")
    c.metric("Reserve", f"{f['reserve_mad']:,.0f} MAD")
    d.metric("Spend limit", f"{f['spend_limit_mad']:,.0f} MAD")
    e.metric("State version", f"v{f['state_version']}")


# ================================================================== FARMER VIEW
if view.startswith("👨"):
    st.subheader(f"{farm['name']} · {farm['area_ha']} ha {farm['crop']} · {farm['growth_stage']}")
    farm_summary(farm)

    _, fx = api("GET", "/fixtures")
    left, right = st.columns([3, 2])
    with left:
        st.markdown("#### 💬 Kteb lina b d-darija")
        text = st.text_area("Message", value=fx["demo_farm"]["crop_report_example_darija"], height=90,
                            label_visibility="collapsed")
        kind = st.radio("Type", ["Crop report (new problem)", "Extra observation / answer"], horizontal=True)
        if st.button("Sift ➜ Send", type="primary"):
            etype = "crop_report" if kind.startswith("Crop") else "observation"
            with st.spinner("L-M3ALLEM kaykhdem m3a l-khobara..."):
                code, out = api("POST", f"/farms/{FARM}/events", FARMER,
                                json={"type": etype, "text": text, "idempotency_key": f"ui-{uuid.uuid4().hex}"})
            show_result(code, out)
            if code == 200:
                st.session_state["last_explanation"] = out["run"].get("explanation")
                st.rerun()

        code, cur = api("GET", f"/farms/{FARM}/plans/current", FARMER)
        plan = cur.get("plan") if code == 200 else None
        st.markdown("#### 📋 Plan")
        if plan:
            exp = plan["explanation"]
            box = st.success if plan["status"] == "approved" else st.info
            box(exp["darija"])
            with st.expander("English gloss (for the jury)"):
                st.write(exp["english"])
            st.caption(f"{plan['plan_id']} · status **{plan['status']}** · state v{plan['state_version']} · "
                       f"hash {plan['content_hash'][:12]}… · expires {plan['expires_at']} · text: {exp['mode']}")
            if plan["status"] == "proposed":
                if st.button(f"✅ Kanwafe9 3la plan {plan['selected_option']} (approve exact version)", type="primary"):
                    code, out = api("POST", f"/plans/{plan['plan_id']}/approve", FARMER, json={
                        "content_hash": plan["content_hash"], "state_version": plan["state_version"],
                        "idempotency_key": f"approve-{plan['plan_id']}"})
                    show_result(code, out)
                    if code == 200:
                        st.rerun()
        else:
            last = st.session_state.get("last_explanation")
            if last:
                st.warning(last["darija"])
                with st.expander("English gloss"):
                    st.write(last["english"])
            else:
                st.write("Ma kayn 7ta plan daba. Sift chi message.")

    with right:
        code, clar = api("GET", f"/farms/{FARM}/clarifications", FARMER)
        open_q = [c for c in clar if c["status"] == "open"][:3] if code == 200 else []
        if open_q:
            st.markdown("#### ❓ FELLAH AI kaysowlek")
            for q in open_q:
                (st.error if q["blocking"] else st.warning)(q["question_darija"])
                st.caption(q["question_en"] + (" · blocking" if q["blocking"] else " · non-blocking"))
        st.markdown("#### ✔️ Tasks")
        code, tasks = api("GET", f"/farms/{FARM}/tasks", FARMER)
        if code == 200 and tasks:
            for t in tasks:
                icon = "🟢" if t["status"] == "open" else "⚪"
                strike = "~~" if t["status"] == "superseded" else ""
                st.markdown(f"{icon} {strike}{t['title']}{strike}  \n<small>{t['title_en']} · {t['plan_id']} · "
                            f"{t['status']}</small>", unsafe_allow_html=True)
        else:
            st.caption("No tasks yet. Tasks are created only after you approve a plan.")

# ================================================================== MISSION CONTROL
else:
    st.subheader("🛰️ Mission Control (operator / jury view)")
    if farm:
        farm_summary(farm)
    _, fx = api("GET", "/fixtures")

    st.markdown("##### Demo controls")
    b1, b2, b3, b4, b5 = st.columns(5)
    action = None
    if b1.button("1 · Seed scenario", width="stretch"):
        action = api("POST", "/demo/seed", OPS)
        st.session_state.pop("last_explanation", None)
    if b2.button("2 · Submit crop report", width="stretch"):
        action = api("POST", f"/farms/{FARM}/events", FARMER, json={
            "type": "crop_report", "text": fx["demo_farm"]["crop_report_example_darija"],
            "idempotency_key": "mc-crop-report-1"})
    if b3.button("3 · Check subsidy claim", width="stretch"):
        action = api("POST", f"/farms/{FARM}/events", FARMER, json={
            "type": "external_claim", "text": fx["demo_farm"]["subsidy_claim_example_darija"],
            "idempotency_key": "mc-subsidy-1"})
    if b4.button("4 · Denied ledger request", width="stretch"):
        action = api("POST", "/demo/unauthorized-ledger-write", OPS)
    w = fx["demo_farm"]["water_update_example"]
    if b5.button(f"5 · Water update → {w['new_water_m3']} m³", width="stretch"):
        action = api("POST", f"/farms/{FARM}/events", OPS, json={
            "type": "water_update", "idempotency_key": "mc-water-14", "payload": w})
    st.caption("Farmer approval happens in the Farmer view (exact plan version + hash). Buttons 2, 3 and 5 use fixed "
               "idempotency keys: clicking twice replays the same event and creates no new run or task.")
    if action:
        code, out = action
        show_result(code, out)
        if code == 200:
            st.session_state["mc_last"] = out
            st.rerun()
    if st.session_state.get("mc_last"):
        with st.expander("Last action response (raw backend JSON)", expanded=False):
            st.json(st.session_state["mc_last"])
    if not farm:
        st.stop()

    code, runs = api("GET", f"/farms/{FARM}/runs", OPS)
    tabs = st.tabs(["Execution trace", "Agent findings", "Scenario comparison", "Evidence & claims",
                    "ASSAS audit", "Plans & tasks", "Fixture inputs"])
    run_ids = [r["run_id"] for r in runs] if code == 200 else []
    labels = {r["run_id"]: f"{r['run_id']} · {r['status']} · v{r['state_version_start']}→v{r['state_version_end']} · "
                           f"{r['created_at']}" for r in runs} if code == 200 else {}
    decision_idx = next((i for i, r in enumerate(runs) if r["plan_id"] or r["status"] == "escalated"), 0) if run_ids else 0
    sel = st.sidebar.selectbox("Run (default: latest decision run)", run_ids, index=decision_idx,
                               format_func=lambda x: labels.get(x, x)) if run_ids else None
    detail = api("GET", f"/runs/{sel}", OPS)[1] if sel else None

    with tabs[0]:
        if detail:
            r = detail["run"]
            st.markdown(f"**{r['run_id']}** · state `{r['state']}` · mode `{r['mode']}` · plan `{r['plan_id']}`")
            rows = [{"#": t["seq"], "state": t["state"], "actor": t["actor"], "action": t["action"],
                     "detail": json.dumps(t["detail"], ensure_ascii=False)[:400]} for t in detail["trace"]]
            st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True, height=520)
        else:
            st.info("No runs yet.")

    with tabs[1]:
        if detail:
            for res in detail["specialist_results"]:
                reused = f" · reused from {res['reused_from_run']}" if res.get("reused_from_run") else ""
                with st.expander(f"{res['agent'].upper()} · {res['status']} · state v{res['state_version']} · "
                                 f"{res['mode']}{reused}", expanded=False):
                    for f in res["findings"]:
                        st.markdown(f"- **{f['type']}**: {f['summary']}  `{', '.join(f['evidence_ids'])}`")
                    if res["missing_information"]:
                        st.markdown("**Missing information:** " + ", ".join(res["missing_information"]))
                    if res["proposed_actions"]:
                        st.markdown("**Proposed actions:** " + "; ".join(a["detail"] for a in res["proposed_actions"]))
                    st.caption(f"constraints: {json.dumps(res['constraints'])} · evidence: {', '.join(res['evidence_ids'])}")

    with tabs[2]:
        dec = (detail or {}).get("run", {}).get("summary", {}) or {}
        dec = dec.get("decision")
        if dec:
            out = pd.DataFrame(dec["outcomes"])
            out["result"] = out.apply(lambda r: f"{r['net_mad']:,.0f}" if r["feasible"] else "✗ " + "; ".join(r["violations"]), axis=1)
            st.markdown("**Net proceeds (MAD) per plan and scenario** (gross − cost; ✗ = hard-constraint violation)")
            st.dataframe(out.pivot(index="plan_option", columns="scenario_id", values="result"), width="stretch")
            st.markdown("**Scenario water caps (m³)** = min(scenario cap, current confirmed water)")
            st.dataframe(out.pivot(index="plan_option", columns="scenario_id", values="water_cap_m3"), width="stretch")
            st.markdown("**Ranking of surviving plans (max-min worst-case net)**")
            st.dataframe(pd.DataFrame(dec["ranking"]), width="stretch", hide_index=True)
            if dec["rejected"]:
                st.markdown("**Rejected plans**")
                for k, v in dec["rejected"].items():
                    st.markdown(f"- **{k}**: " + " | ".join(v))
            if dec["status"] == "no_feasible_plan":
                st.error(f"No feasible plan. Blocking constraint(s): {', '.join(dec['blocking_constraints'])}")
            else:
                st.success(f"Selected: plan {dec['selected_option']} · remaining cash {dec['remaining_cash_mad']:,.0f} MAD · "
                           f"remaining water {dec['remaining_water_m3']:g} m³")
            st.markdown("**Scenario assumptions (fixture inputs, applied by deterministic calculators)**")
            st.dataframe(pd.DataFrame(fx["scenarios"]["library"]), width="stretch", hide_index=True)
        else:
            st.info("Select a run that reached the Decision Council (crop report or water update).")

    with tabs[3]:
        _, ev = api("GET", f"/farms/{FARM}/evidence", OPS)
        st.markdown("**Evidence register** (provenance, timestamp, verification status)")
        st.dataframe(pd.DataFrame(ev), width="stretch", hide_index=True)
        _, claims = api("GET", f"/farms/{FARM}/claims", OPS)
        st.markdown("**External claims checked by ASSAS Investigator** (only confirmed funds change cash)")
        st.dataframe(pd.DataFrame(claims), width="stretch", hide_index=True)

    with tabs[4]:
        _, sec = api("GET", "/security/events", OPS)
        st.markdown("**Guardian alerts**")
        if sec["alerts"]:
            for a in sec["alerts"]:
                st.error(f"[{a['severity'].upper()}] {a['rule']} · {a['message']} → containment: {a['containment']} "
                         f"(run {a['run_id']}, audit #{a['audit_id']})")
        else:
            st.caption("No alerts.")
        st.markdown("**Sanitized tool audit (policy gateway decisions)**")
        audit = pd.DataFrame(sec["audit"])
        if not audit.empty:
            only_deny = st.checkbox("Show denials only")
            if only_deny:
                audit = audit[audit["decision"] == "deny"]
            st.dataframe(audit, width="stretch", hide_index=True, height=380)
        st.markdown("**Guardian restrictions**")
        st.dataframe(pd.DataFrame(sec["restrictions"]), width="stretch", hide_index=True)
        _, sysst = api("GET", "/system/status")
        with st.expander("Tool permission allowlist (least privilege)"):
            st.dataframe(pd.DataFrame(sysst["tools"]), width="stretch", hide_index=True)

    with tabs[5]:
        _, plans = api("GET", f"/farms/{FARM}/plans", OPS)
        st.dataframe(pd.DataFrame([{k: p[k] for k in ("plan_id", "version", "state_version", "selected_option", "status",
                                                      "content_hash", "created_at", "expires_at", "run_id")} for p in plans]),
                     width="stretch", hide_index=True)
        _, tasks = api("GET", f"/farms/{FARM}/tasks", FARMER)
        st.dataframe(pd.DataFrame(tasks), width="stretch", hide_index=True)

    with tabs[6]:
        st.caption("Inputs only. Computed outputs never live in fixtures; they come from the runs above.")
        st.markdown("**Plan templates**")
        st.dataframe(pd.DataFrame([{k: v for k, v in t.items() if k != "actions"} for t in fx["plans"]["templates"]]),
                     width="stretch", hide_index=True)
        st.markdown("**Buyer offers (synthetic)**")
        st.dataframe(pd.DataFrame(fx["offers"]["offers"]), width="stretch", hide_index=True)
        st.markdown("**Weather fixture & FAO-56 assumptions**")
        st.json(fx["weather"])
        st.markdown("**Farm fixture**")
        st.json(fx["demo_farm"])
