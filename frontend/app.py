"""FELLAH AI - Streamlit UI. Presentation only: every value shown comes from the FastAPI backend."""
from __future__ import annotations

import json
import os
import sys
import uuid
from pathlib import Path

import pandas as pd
import requests
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent))
import theme as T  # noqa: E402
from theme import esc  # noqa: E402

API = os.environ.get("FELLAH_API_URL", "http://127.0.0.1:8000")
FARM = "demo-01"
FARMER = {"X-Demo-Token": "demo-farmer-token"}
OPS = {"X-Demo-Token": "demo-operator-token"}
SCEN = {"normal": "normal", "water_cut": "water cut", "price_drop": "price −20%", "combined": "combined shock",
        "rain_surplus": "rain surplus"}

st.set_page_config(page_title="FELLAH AI", page_icon="🍅", layout="wide")
T.inject()


@st.cache_resource(show_spinner="Starting the FELLAH AI backend…")
def ensure_backend(url: str) -> str:
    """Single-process hosting (e.g. Streamlit Community Cloud): if no API answers at `url`, start the same
    FastAPI app in a background thread of this process and seed the demo farm once. Locally, run_demo.sh
    already runs the API, so this just finds it and returns."""
    import threading
    import time

    def up() -> bool:
        try:
            return requests.get(url + "/health", timeout=2).ok
        except requests.RequestException:
            return False

    if up():
        return "external"
    import uvicorn
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from backend.api.main import app as fastapi_app

    port = int(url.rsplit(":", 1)[1])
    server = uvicorn.Server(uvicorn.Config(fastapi_app, host="127.0.0.1", port=port, log_level="warning"))
    threading.Thread(target=server.run, daemon=True).start()
    for _ in range(120):
        if up():
            break
        time.sleep(0.25)
    if requests.get(f"{url}/farms/{FARM}/state", headers=FARMER, timeout=10).status_code != 200:
        requests.post(url + "/demo/seed", headers=OPS, timeout=30)
    return "embedded"


if os.environ.get("FELLAH_EMBED_API", "1") != "0":
    ensure_backend(API)


def api(method: str, path: str, headers=None, **kw):
    try:
        r = requests.request(method, API + path, headers=headers or {}, timeout=60, **kw)
    except requests.RequestException as e:
        T.alert("backend unreachable", f"{API}", str(e)[:200])
        st.stop()
    try:
        body = r.json()
    except ValueError:
        body = {"detail": r.text}
    return r.status_code, body


def show_error(code: int, body) -> None:
    if code >= 400:
        T.alert(f"HTTP {code}", str(body.get("detail") if isinstance(body, dict) else body))


def fmt(x, unit=""):
    return "—" if x is None else (f"{x:,.0f}" if float(x) == int(x) else f"{x:,.1f}") + unit


# ------------------------------------------------------------------ shared state
_, health = api("GET", "/health")
llm_on = health.get("mode") == "llm"
mode_label = f"llm · {health.get('model')}" if llm_on else "local rules · no llm"
code, farm = api("GET", f"/farms/{FARM}/state", FARMER)
if code != 200:
    farm = None

# ------------------------------------------------------------------ sidebar = explorer
with st.sidebar:
    st.markdown('<div class="sl-side-h">FELLAH AI</div>', unsafe_allow_html=True)
    start_idx = 1 if st.query_params.get("view") == "mission" else 0   # deep link: ?view=mission
    view = st.radio("Views", ["farmer", "mission"], index=start_idx,
                    format_func=lambda v: "01 · Farmer view" if v == "farmer" else "02 · Mission control")
    if farm:
        st.markdown(f"""<div class="sl-neo">
<b>farm</b>@<b>{esc(farm['farm_id'])}</b><br>
──────────────<br>
crop&nbsp;&nbsp;&nbsp;: <span>{esc(farm['crop'])} · {esc(farm['growth_stage'])}</span><br>
area&nbsp;&nbsp;&nbsp;: <span>{esc(farm['area_ha'])} ha</span><br>
region : <span>{esc(farm['region'])}</span><br>
state&nbsp;&nbsp;: <span>v{esc(farm['state_version'])}</span><br>
api&nbsp;&nbsp;&nbsp;&nbsp;: <span>{esc(API.replace('http://', ''))}</span>
</div>""", unsafe_allow_html=True)

stat_items = ([("water · confirmed", fmt(farm["water_m3"]), "m³"), ("confirmed cash", fmt(farm["confirmed_cash_mad"]), "MAD"),
               ("reserve", fmt(farm["reserve_mad"]), "MAD"), ("spend limit", fmt(farm["spend_limit_mad"]), "MAD"),
               ("state version", f"v{farm['state_version']}", "")] if farm else [])

badges = [("synthetic data", "warn"), (mode_label, "on"), ("no payments · no pumps · no dosages", "")]


def agent_status(detail: dict | None) -> dict:
    """Which agents really worked in a run (from its persisted specialist results)."""
    if not detail:
        return {}
    out = {"l-m3allem": "ran"}
    for r in detail["specialist_results"]:
        out[r["agent"]] = "reused" if r.get("reused_from_run") else "ran"
    return out


def council_line(detail: dict | None) -> str:
    dec = ((detail or {}).get("run", {}).get("summary") or {}).get("decision")
    if not dec:
        return "not needed in this run (no confirmed change to farm state)."
    if dec["status"] == "no_feasible_plan":
        return f"found no feasible plan — blocked by {', '.join(dec['blocking_constraints'])}; escalated, never relaxed."
    best = dec["ranking"][0]
    rej = ", ".join(f"{k}" for k in dec["rejected"]) or "none"
    return (f"selected plan {dec['selected_option']} — best worst-case net {fmt(best['worst_case_net_mad'])} MAD "
            f"across {len(dec['scenarios'])} scenarios; rejected: {rej}.")


def guardian_line() -> str:
    _, sec = api("GET", "/security/events", OPS)
    denies = sum(a["decision"] == "deny" for a in sec["audit"])
    return (f"{len(sec['audit'])} tool calls checked by the policy gateway · {denies} denied · "
            f"{len(sec['alerts'])} alert(s) raised.")


# ================================================================== FARMER VIEW
if view == "farmer":
    T.header("FARMER VIEW", "One coordinated", "farm plan",
             "Write in Darija. Water, crop health, money and market are checked together.",
             "No expensive infrastructure required.", "01 / 02", badges)
    if not farm:
        T.term("FELLAH AI", "Ma kayn 7ta data. Open Mission control and run 01 · seed scenario.",
               "No demo data yet. Seed it from Mission control.", "warn")
        st.stop()
    T.stats(stat_items)
    _, fx = api("GET", "/fixtures")
    left, right = st.columns([3, 2], gap="large")

    with left:
        T.title("Kteb lina b d-darija", "write to your farm team", "01")
        text = st.text_area("Message", value=fx["demo_farm"]["crop_report_example_darija"], height=96,
                            label_visibility="collapsed")
        c1, c2 = st.columns([3, 2])
        kind = c1.radio("Type", ["crop report", "extra observation"], horizontal=True, label_visibility="collapsed")
        if c2.button("sift ➜ send", type="primary", width="stretch"):
            etype = "crop_report" if kind == "crop report" else "observation"
            with st.spinner("l-m3allem kaykhdem m3a l-khobara..."):
                code, out = api("POST", f"/farms/{FARM}/events", FARMER,
                                json={"type": etype, "text": text, "idempotency_key": f"ui-{uuid.uuid4().hex}"})
            show_error(code, out)
            if code == 200:
                st.session_state["last_explanation"] = out["run"].get("explanation")
                st.rerun()

        st.write("")
        code, cur = api("GET", f"/farms/{FARM}/plans/current", FARMER)
        plan = cur.get("plan") if code == 200 else None
        T.title("L-plan", plan["plan_id"] if plan else "", "02")
        if plan:
            exp = plan["explanation"]
            approved = plan["status"] == "approved"
            T.term("L-M3ALLEM · " + ("approved plan" if approved else "recommendation"), exp["darija"], exp["english"], "ok" if approved else "info")
            T.meta([("status", plan["status"]), ("state", f"v{plan['state_version']}"),
                    ("hash", plan["content_hash"][:12] + "…"), ("expires", plan["expires_at"][:16].replace("T", " ")),
                    ("text", exp["mode"])])
            if plan["status"] == "proposed":
                if st.button(f"✓ kanwafe9 — approve plan {plan['selected_option']} (exact version)", type="primary"):
                    code, out = api("POST", f"/plans/{plan['plan_id']}/approve", FARMER, json={
                        "content_hash": plan["content_hash"], "state_version": plan["state_version"],
                        "idempotency_key": f"approve-{plan['plan_id']}"})
                    show_error(code, out)
                    if code == 200:
                        st.rerun()
        else:
            last = st.session_state.get("last_explanation")
            if last:
                T.term("L-M3ALLEM", last["darija"], last["english"], "warn")
            else:
                T.term("L-M3ALLEM", "Ma kayn 7ta plan daba. Sift chi message.",
                       "No plan yet. Send a message.", "info")

    with right:
        code, clar = api("GET", f"/farms/{FARM}/clarifications", FARMER)
        open_q = [c for c in clar if c["status"] == "open"][:3] if code == 200 else []
        if open_q:
            T.title("FELLAH AI kaysowlek", f"{len(open_q)} open", "03")
            for q in open_q:
                T.term("question" + (" · blocking" if q["blocking"] else " · optional"), q["question_darija"],
                       q["question_en"], "err" if q["blocking"] else "warn")
                st.write("")
        code, tasks = api("GET", f"/farms/{FARM}/tasks", FARMER)
        tasks = tasks if code == 200 else []
        n_open = sum(t["status"] == "open" for t in tasks)
        T.title("Tasks", f"{n_open} open · {len(tasks) - n_open} closed", "04")
        with st.container(border=True):
            if tasks:
                T.rows([("●" if t["status"] == "open" else "○", t["title"],
                         f"{t['title_en']} · {t['plan_id']} · {t['status']}", t["status"] == "open") for t in tasks])
            else:
                T.rows([("○", "Ma kayn 7ta mohimma.", "Tasks appear only after you approve a plan.", True)])

    st.write("")
    T.title("Who worked on this plan", "live from the plan's run", "05")
    pdetail = api("GET", f"/runs/{plan['run_id']}", FARMER)[1] if plan else None
    T.staircase(agent_status(pdetail), council_line(pdetail),
                "monitors every AI tool call and blocks unauthorized decisions before they happen.")

# ================================================================== MISSION CONTROL
else:
    T.header("MISSION CONTROL", "Every decision,", "traced and checked",
             "Real execution trace, agent findings, scenario stress-test and the ASSAS security log.",
             "Same backend as the farmer — nothing is staged.", "02 / 02", badges)
    if farm:
        T.stats(stat_items)
    _, fx = api("GET", "/fixtures")

    T.title("Demo controls", "02 · 03 · 05 use fixed idempotency keys: clicking twice replays, never duplicates", "01")
    w = fx["demo_farm"]["water_update_example"]
    b = st.columns(5)
    action = None
    if b[0].button("01 · seed scenario", width="stretch"):
        action = api("POST", "/demo/seed", OPS)
        st.session_state.pop("last_explanation", None)
    if b[1].button("02 · crop report", width="stretch"):
        action = api("POST", f"/farms/{FARM}/events", FARMER, json={
            "type": "crop_report", "text": fx["demo_farm"]["crop_report_example_darija"],
            "idempotency_key": "mc-crop-report-1"})
    if b[2].button("03 · subsidy claim", width="stretch"):
        action = api("POST", f"/farms/{FARM}/events", FARMER, json={
            "type": "external_claim", "text": fx["demo_farm"]["subsidy_claim_example_darija"],
            "idempotency_key": "mc-subsidy-1"})
    if b[3].button("04 · denied write", width="stretch"):
        action = api("POST", "/demo/unauthorized-ledger-write", OPS)
    if b[4].button(f"05 · water → {w['new_water_m3']} m³", width="stretch"):
        action = api("POST", f"/farms/{FARM}/events", OPS, json={
            "type": "water_update", "idempotency_key": "mc-water-14", "payload": w})
    if action:
        code, out = action
        show_error(code, out)
        if code == 200:
            st.session_state["mc_last"] = out
            st.rerun()
    if st.session_state.get("mc_last"):
        with st.expander("last response · raw backend json"):
            st.json(st.session_state["mc_last"])
    if not farm:
        T.term("FELLAH AI", "No demo data yet. Run 01 · seed scenario.", tone="warn")
        st.stop()

    code, runs = api("GET", f"/farms/{FARM}/runs", OPS)
    runs = runs if code == 200 else []
    run_ids = [r["run_id"] for r in runs]
    labels = {r["run_id"]: f"{r['status']} · {r['run_id'][-6:]}" for r in runs}
    with st.sidebar:
        st.markdown('<div class="sl-side-h" style="margin-top:1.2rem">Runs</div>', unsafe_allow_html=True)
        decision_idx = next((i for i, r in enumerate(runs) if r["plan_id"] or r["status"] == "escalated"), 0)
        sel = st.selectbox("run", run_ids, index=decision_idx, format_func=lambda x: labels.get(x, x),
                           label_visibility="collapsed") if run_ids else None
    detail = api("GET", f"/runs/{sel}", OPS)[1] if sel else None

    st.write("")
    T.title("Agent team for this run", sel or "", "02")
    T.staircase(agent_status(detail), council_line(detail), guardian_line())
    tabs = st.tabs(["Trace", "Agents", "Scenarios", "Evidence", "ASSAS audit", "Plans & tasks", "Fixtures"])

    with tabs[0]:
        if detail:
            r = detail["run"]
            T.meta([("run", r["run_id"]), ("state", r["state"]), ("mode", r["mode"]), ("plan", r["plan_id"] or "—"),
                    ("state", f"v{r['state_version_start']} → v{r['state_version_end']}")])
            lines = []
            for t in detail["trace"]:
                d = json.dumps(t["detail"], ensure_ascii=False) if t["detail"] is not None else ""
                lines.append(f'<div class="l"><span class="n">{t["seq"]:02d}</span><span class="st">{esc(t["state"])}</span>'
                             f'<span class="a">{esc(t["actor"])}</span><span class="d">{esc(t["action"])} '
                             f'<i>{esc(d[:320])}{"…" if len(d) > 320 else ""}</i></span></div>')
            st.markdown(f'<div class="sl-log">{"".join(lines)}</div>', unsafe_allow_html=True)
        else:
            T.term("trace", "No runs yet.", tone="warn")

    with tabs[1]:
        if detail:
            for res in detail["specialist_results"]:
                reused = f" · reused ← {res['reused_from_run']}" if res.get("reused_from_run") else ""
                with st.expander(f"{res['agent'].upper()}  ·  {res['status']}  ·  v{res['state_version']}  ·  {res['mode']}{reused}"):
                    T.rows([("›", f["summary"], f"{f['type']} · evidence: {', '.join(f['evidence_ids']) or '—'}", True)
                            for f in res["findings"]])
                    if res["missing_information"]:
                        T.meta([("missing", ", ".join(res["missing_information"]))])
                    if res["proposed_actions"]:
                        T.meta([("proposes", " ; ".join(a["detail"] for a in res["proposed_actions"]))])
                    T.meta([("constraints", json.dumps(res["constraints"])), ("evidence", ", ".join(res["evidence_ids"]) or "—")])

    with tabs[2]:
        dec = ((detail or {}).get("run", {}).get("summary") or {}).get("decision")
        if dec:
            scen = dec["scenarios"]
            by = {(o["plan_option"], o["scenario_id"]): o for o in dec["outcomes"]}
            worst = {r["option"]: r for r in dec["ranking"]}
            head = "".join(f"<th>{esc(SCEN.get(s, s))}<br><small>cap {fmt(by[(dec['outcomes'][0]['plan_option'], s)]['water_cap_m3'])} m³</small></th>"
                           for s in scen)
            body = ""
            for opt in sorted({o["plan_option"] for o in dec["outcomes"]}):
                cells = ""
                for s in scen:
                    o = by[(opt, s)]
                    if o["feasible"]:
                        cells += f'<td class="ok">{fmt(o["net_mad"])}</td>'
                    else:
                        cells += f'<td class="bad">✗<small>{esc("; ".join(o["violations"]))}</small></td>'
                wc = f'<td class="ok">{fmt(worst[opt]["worst_case_net_mad"])}</td>' if opt in worst else '<td class="bad">rejected</td>'
                win = "win" if opt == dec["selected_option"] else ""
                body += f'<tr class="{win}"><td>plan {esc(opt)}{" ★" if win else ""}</td>{cells}{wc}</tr>'
            T.title("net proceeds · MAD", "gross − cost per scenario; ✗ = hard-constraint violation; ★ = selected (max-min)")
            st.markdown(f'<table class="sl-table"><tr><th>plan</th>{head}<th>worst case</th></tr>{body}</table>',
                        unsafe_allow_html=True)
            st.write("")
            if dec["status"] == "no_feasible_plan":
                T.term("Decision council", f"No feasible plan. Blocking: {', '.join(dec['blocking_constraints'])}", tone="err")
            else:
                T.term("Decision council · selected",
                       f"plan {dec['selected_option']} · remaining cash {fmt(dec['remaining_cash_mad'])} MAD · "
                       f"remaining water {fmt(dec['remaining_water_m3'])} m³", tone="ok")
            if dec["rejected"]:
                st.write("")
                T.title("rejected")
                T.rows([("✗", f"plan {k}", " | ".join(v), False) for k, v in dec["rejected"].items()])
            st.write("")
            T.title("scenario assumptions", "fixture inputs · applied by deterministic calculators")
            st.dataframe(pd.DataFrame(fx["scenarios"]["library"]), width="stretch", hide_index=True)
        else:
            T.term("Decision council", "Select a run that reached the Council (crop report or water update) in the sidebar.",
                   tone="warn")

    with tabs[3]:
        _, ev = api("GET", f"/farms/{FARM}/evidence", OPS)
        T.title("evidence register", "provenance · timestamp · verification status")
        st.dataframe(pd.DataFrame(ev), width="stretch", hide_index=True)
        _, claims = api("GET", f"/farms/{FARM}/claims", OPS)
        T.title("external claims", "assas investigator · only confirmed funds change cash")
        st.dataframe(pd.DataFrame(claims), width="stretch", hide_index=True)

    with tabs[4]:
        _, sec = api("GET", "/security/events", OPS)
        T.title("guardian alerts", f"{len(sec['alerts'])} total")
        if sec["alerts"]:
            for a in sec["alerts"]:
                T.alert(f"[{a['severity'].upper()}] {a['rule']}", a["message"],
                        f"containment → {a['containment']} · run {a['run_id']} · audit #{a['audit_id']}")
        else:
            T.rows([("○", "No alerts.", "", False)])
        st.write("")
        T.title("policy gateway decisions", "sanitized audit")
        audit = pd.DataFrame(sec["audit"])
        if not audit.empty:
            if st.checkbox("denials only"):
                audit = audit[audit["decision"] == "deny"]
            st.dataframe(audit, width="stretch", hide_index=True, height=380)
        T.title("guardian restrictions")
        st.dataframe(pd.DataFrame(sec["restrictions"]), width="stretch", hide_index=True)
        _, sysst = api("GET", "/system/status")
        with st.expander("tool allowlist · least privilege"):
            st.dataframe(pd.DataFrame(sysst["tools"]), width="stretch", hide_index=True)

    with tabs[5]:
        _, plans = api("GET", f"/farms/{FARM}/plans", OPS)
        T.title("plan versions")
        st.dataframe(pd.DataFrame([{k: p[k] for k in ("plan_id", "version", "state_version", "selected_option", "status",
                                                      "content_hash", "created_at", "expires_at", "run_id")} for p in plans]),
                     width="stretch", hide_index=True)
        _, tasks = api("GET", f"/farms/{FARM}/tasks", FARMER)
        T.title("tasks")
        st.dataframe(pd.DataFrame(tasks), width="stretch", hide_index=True)

    with tabs[6]:
        T.title("fixture inputs", "inputs only · computed outputs never live here")
        st.dataframe(pd.DataFrame([{k: v for k, v in t.items() if k != "actions"} for t in fx["plans"]["templates"]]),
                     width="stretch", hide_index=True)
        T.title("buyer offers · synthetic")
        st.dataframe(pd.DataFrame(fx["offers"]["offers"]), width="stretch", hide_index=True)
        c1, c2 = st.columns(2)
        with c1:
            T.title("weather · fao-56 assumptions")
            st.json(fx["weather"], expanded=False)
        with c2:
            T.title("farm fixture")
            st.json(fx["demo_farm"], expanded=False)

# ------------------------------------------------------------------ footer band
T.footer(f"farm {FARM} · state v{farm['state_version'] if farm else '—'} · {mode_label} · synthetic demo data")
