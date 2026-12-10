"""L-M3ALLEM - bounded, explicit state machine orchestrating one run per event.

RECEIVED -> ROUTING -> INVESTIGATING -> [VERIFYING_CLAIMS] -> ASSEMBLING -> CHALLENGING -> DECIDING
         -> EXPLAINING -> PROPOSED | ESCALATED ; or AWAITING_CLARIFICATION / COMPLETED / FAILED.
Every transition and agent step is written to run_trace (the real execution trace shown in the UI).
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from backend.agents import llm
from backend.agents.khatar import Khatar
from backend.agents.mal import Mal
from backend.agents.nabat import Nabat
from backend.agents.saqi import Saqi
from backend.agents.souk import Souk
from backend.assas.investigator import Investigator
from backend.decision import council
from backend.memory import db
from backend.orchestration import explain
from backend.schemas.models import DecisionConstraints, SpecialistResult
from backend.services import fixtures, state
from backend.services.planning import build_candidates, scenario_objects

TRANSITIONS: dict[str, set[str]] = {
    "RECEIVED": {"ROUTING"},
    "ROUTING": {"INVESTIGATING"},
    "INVESTIGATING": {"VERIFYING_CLAIMS", "AWAITING_CLARIFICATION", "ASSEMBLING", "COMPLETED", "ESCALATED"},
    "VERIFYING_CLAIMS": {"ASSEMBLING", "COMPLETED"},
    "ASSEMBLING": {"CHALLENGING"},
    "CHALLENGING": {"DECIDING"},
    "DECIDING": {"EXPLAINING"},
    "EXPLAINING": {"PROPOSED", "ESCALATED"},
}
TERMINAL = {"PROPOSED", "ESCALATED", "COMPLETED", "AWAITING_CLARIFICATION", "FAILED"}
RUN_STATUS = {"PROPOSED": "proposed", "ESCALATED": "escalated", "COMPLETED": "completed",
              "AWAITING_CLARIFICATION": "needs_clarification", "FAILED": "failed"}
MAX_CLARIFICATION_ROUNDS = 2
DOMAIN_AGENTS = {"nabat": Nabat(), "saqi": Saqi(), "mal": Mal(), "souk": Souk()}
ROUTE_ORDER = ["nabat", "saqi", "mal", "souk"]


class IllegalTransition(Exception):
    pass


class RunMachine:
    def __init__(self, run_id: str, farm_id: str):
        self.run_id, self.farm_id, self.state, self.seq = run_id, farm_id, "RECEIVED", 0

    def trace(self, actor: str, action: str, detail: Any = None) -> None:
        self.seq += 1
        conn = db.connect()
        try:
            conn.execute("INSERT INTO run_trace (run_id, seq, state, actor, action, detail_json, ts) VALUES (?,?,?,?,?,?,?)",
                         (self.run_id, self.seq, self.state, actor, action, db.j(detail), db.now()))
        finally:
            conn.close()

    def go(self, to: str, detail: Any = None) -> None:
        if to != "FAILED" and to not in TRANSITIONS.get(self.state, set()):
            raise IllegalTransition(f"{self.state} -> {to}")
        prev, self.state = self.state, to
        self.trace("l-m3allem", f"transition {prev} -> {to}", detail)
        conn = db.connect()
        try:
            conn.execute("UPDATE runs SET state=?, status=? WHERE run_id=?",
                         (to, RUN_STATUS.get(to, "running"), self.run_id))
        finally:
            conn.close()


def _save_result(r: SpecialistResult) -> None:
    conn = db.connect()
    try:
        conn.execute("INSERT INTO specialist_results VALUES (?,?,?,?,?,?,?,?,?,?)",
                     (r.result_id, r.run_id, r.farm_id, r.agent, r.state_version, r.status, r.model_dump_json(),
                      r.input_fingerprint, r.reused_from_run, db.now()))
    finally:
        conn.close()


def _latest_result(farm_id: str, agent: str) -> Optional[SpecialistResult]:
    r = db.row("SELECT body_json FROM specialist_results WHERE farm_id=? AND agent=? ORDER BY created_at DESC, rowid DESC LIMIT 1",
               (farm_id, agent))
    return SpecialistResult(**json.loads(r["body_json"])) if r else None


def _ctx_data(farm_id: str) -> dict:
    obs = db.rows("SELECT evidence_id FROM evidence WHERE farm_id=? AND kind='observation' ORDER BY created_at, evidence_id",
                  (farm_id,))
    claims = db.rows("SELECT claim_id, status, text FROM external_claims WHERE farm_id=? ORDER BY created_at", (farm_id,))
    water_ev = db.row("SELECT evidence_id FROM evidence WHERE farm_id=? AND kind='water_quota' AND status='confirmed'"
                      " ORDER BY created_at DESC LIMIT 1", (farm_id,))
    return {"observation_ids": [o["evidence_id"] for o in obs],
            "claim_states": [(c["claim_id"], c["status"]) for c in claims],
            "claim_texts": {c["claim_id"]: c["text"] for c in claims},
            "water_evidence_id": water_ev["evidence_id"] if water_ev else None}


def content_hash(content: dict) -> str:
    return hashlib.sha256(json.dumps(content, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()


class M3allem:
    actor = "agent:l-m3allem"

    def handle(self, event: dict, change: Optional[dict] = None) -> dict:
        farm = state.get_farm(event["farm_id"])
        run_id = db.new_id("run")
        mode = llm.status()["mode"]
        conn = db.connect()
        try:
            conn.execute("INSERT INTO runs (run_id, farm_id, event_id, status, state, state_version_start, mode,"
                         " created_at) VALUES (?,?,?,?,?,?,?,?)",
                         (run_id, farm.farm_id, event["event_id"], "running", "RECEIVED", farm.state_version, mode, db.now()))
        finally:
            conn.close()
        m = RunMachine(run_id, farm.farm_id)
        m.trace("l-m3allem", "event_received", {"event_id": event["event_id"], "type": event["type"],
                                                "state_version": farm.state_version, "mode": mode,
                                                "material_change": change})
        try:
            summary = self._run(m, event, change)
        except Exception as e:
            m.go("FAILED", {"error": f"{type(e).__name__}: {e}"})
            summary = {"error": str(e)}
        f2 = state.get_farm(farm.farm_id)
        conn = db.connect()
        try:
            conn.execute("UPDATE runs SET summary_json=?, finished_at=?, state_version_end=?, plan_id=? WHERE run_id=?",
                         (db.j(summary), db.now(), f2.state_version, summary.get("plan_id"), run_id))
        finally:
            conn.close()
        return {"run_id": run_id, "state": m.state, "status": RUN_STATUS.get(m.state, "running"), **summary}

    # ------------------------------------------------------------------ main flow
    def _run(self, m: RunMachine, event: dict, change: Optional[dict]) -> dict:
        farm = state.get_farm(m.farm_id)
        ctx = _ctx_data(m.farm_id)
        etype = event["type"]

        # ROUTING: pick specialists; reuse still-valid findings (same input fingerprint)
        m.go("ROUTING")
        forced = {"crop_report": {"nabat"}, "observation": {"nabat"}, "water_update": {"saqi"},
                  "external_claim": {"mal"}}.get(etype, set())
        to_run, reused = [], {}
        candidates = ["mal"] if etype == "external_claim" else ROUTE_ORDER
        for name in candidates:
            agent = DOMAIN_AGENTS[name]
            prev = _latest_result(m.farm_id, name)
            fp = agent.input_fingerprint(farm, ctx)
            if name not in forced and prev is not None and prev.input_fingerprint == fp:
                reused[name] = prev
            else:
                to_run.append(name)
        m.trace("l-m3allem", "route", {
            "event_type": etype, "run": to_run, "reuse": {k: v.run_id for k, v in reused.items()},
            "skipped": [a for a in ROUTE_ORDER if a not in candidates],
            "why": "event-forced specialists rerun; others rerun only if their inputs changed"})

        # INVESTIGATING
        m.go("INVESTIGATING")
        results: dict[str, SpecialistResult] = {}
        for name in ROUTE_ORDER:
            if name in reused:
                r = reused[name].model_copy(update={"result_id": db.new_id(f"res-{name}"), "run_id": m.run_id,
                                                    "reused_from_run": reused[name].reused_from_run or reused[name].run_id})
                _save_result(r)
                results[name] = r
                m.trace(f"agent:{name}", "reused_finding", {"from_run": r.reused_from_run, "state_version": r.state_version,
                                                            "status": r.status})
            elif name in to_run:
                r = DOMAIN_AGENTS[name].run(m.farm_id, m.run_id, ctx)
                _save_result(r)
                results[name] = r
                m.trace(f"agent:{name}", "finding", {"status": r.status, "findings": [f.summary for f in r.findings],
                                                     "evidence_ids": r.evidence_ids,
                                                     "missing_information": r.missing_information, "mode": r.mode})

        # Claims flagged by MAL go to ASSAS Investigator
        if results.get("mal") and results["mal"].data.get("pending_claims"):
            m.go("VERIFYING_CLAIMS", {"claims": results["mal"].data["pending_claims"]})
            verdicts = self._verify_claims(m, farm, ctx)
            results["mal"] = DOMAIN_AGENTS["mal"].run(m.farm_id, m.run_id, _ctx_data(m.farm_id))
            _save_result(results["mal"])
            limit = results["mal"].constraints["spend_limit_mad"]
            m.trace("agent:mal", "finding", {"status": results["mal"].status,
                                             "findings": [f.summary for f in results["mal"].findings],
                                             "note": "re-run after verification; only confirmed funds count"})
            if etype == "external_claim":
                msg = explain.claim(verdicts, limit)
                m.go("COMPLETED", {"reason": "no confirmed state change; current plan (if any) stays valid",
                                   "spend_limit_mad": limit})
                return {"explanation": msg, "verdicts": verdicts, "spend_limit_mad": limit}

        if etype == "external_claim":
            m.go("COMPLETED", {"reason": "no pending claim"})
            return {}

        # Clarification loop (blocking only when it affects feasibility)
        blocking = [n for n in ("saqi", "souk") if results.get(n) and results[n].status in ("blocked", "needs_information")]
        nonblocking = [n for n in ("nabat",) if results.get(n) and results[n].status == "needs_information"]
        for n in nonblocking:
            self._clarification(m, n, results[n], blocking=False)
        if blocking:
            rounds = (db.row("SELECT COUNT(*) AS n FROM runs WHERE farm_id=? AND status='needs_clarification'",
                             (m.farm_id,))["n"])
            for n in blocking:
                self._clarification(m, n, results[n], blocking=True)
            if rounds >= MAX_CLARIFICATION_ROUNDS:
                m.go("ESCALATED", {"reason": f"missing information after {rounds} clarification rounds", "agents": blocking})
                return {"explanation": explain.clarify_water(), "missing": blocking}
            m.go("AWAITING_CLARIFICATION", {"agents": blocking,
                                            "missing": {n: results[n].missing_information for n in blocking}})
            return {"explanation": explain.clarify_water(), "missing": blocking}

        if etype == "observation" and not self._nabat_changed(m.farm_id, results["nabat"]):
            m.go("COMPLETED", {"reason": "NABAT constraints unchanged; no replanning needed"})
            return {"explanation": {"darija": "Chokran, sjjelna l-mola7aza. L-plan ba9i sali7.",
                                    "english": "Thanks, observation recorded. The current plan stays valid.",
                                    "mode": "local_rules"}}

        # ASSEMBLING
        m.go("ASSEMBLING")
        souk = results["souk"]
        ev = sorted(set(results["saqi"].evidence_ids + results["nabat"].evidence_ids + results["mal"].evidence_ids
                        + [souk.data["best_offer_id"]]))
        plans = build_candidates(souk.data["best_net_mad_per_kg"], evidence_ids=ev)
        m.trace("l-m3allem", "candidates", [{"option": p.option, "water_m3": p.water_m3, "cost_mad": p.cost_mad,
                                             "normal_gross_mad": p.normal_gross_mad,
                                             "actions": [a.type for a in p.actions]} for p in plans])

        # CHALLENGING
        m.go("CHALLENGING")
        wx = fixtures.weather()
        kh = Khatar().run(m.farm_id, m.run_id, {"plans_include_sale": any(
            a.type == "contact_buyer" for p in plans for a in p.actions), "forecast_rain_mm": wx["rain_mm_total"]})
        _save_result(kh)
        m.trace("agent:l-khatar", "scenarios", {"selected": kh.data["selected"],
                                                "findings": [f.summary for f in kh.findings]})

        # DECIDING
        m.go("DECIDING")
        mal_c = results["mal"].constraints
        nab_c = results["nabat"].constraints
        cons = DecisionConstraints(
            current_water_m3=results["saqi"].constraints["water_cap_m3"],
            spend_limit_mad=mal_c["spend_limit_mad"], confirmed_cash_mad=mal_c["confirmed_cash_mad"],
            reserve_mad=mal_c["reserve_mad"],
            authorized_action_types=fixtures.plan_templates()["authorized_action_types"],
            forbid_chemical_without_diagnosis=nab_c.get("forbid_chemical_without_diagnosis", True),
            require_inspection=nab_c.get("require_inspection", False))
        decision = council.evaluate(plans, scenario_objects(kh.data["selected"]), cons)
        m.trace("decision-council", "decision", {"status": decision.status, "selected": decision.selected_option,
                                                 "ranking": decision.ranking, "rejected": decision.rejected,
                                                 "blocking": decision.blocking_constraints})

        # EXPLAINING
        m.go("EXPLAINING")
        by_opt = {p.option: p for p in plans}
        if decision.status == "no_feasible_plan":
            msg = explain.no_plan(decision, change)
            self._clarification(m, "l-m3allem", None, blocking=True, text=msg)
            m.go("ESCALATED", {"blocking_constraints": decision.blocking_constraints})
            return {"explanation": msg, "decision": decision.model_dump()}
        msg = explain.selected(decision, by_opt, mal_c, results["nabat"].data, change)
        m.trace("l-m3allem", "explanation", {"mode": msg["mode"]})
        plan_id = self._propose(m, farm.state_version, decision, by_opt, cons, msg, kh.data["selected"], results)
        m.go("PROPOSED", {"plan_id": plan_id, "selected": decision.selected_option})
        return {"plan_id": plan_id, "selected_option": decision.selected_option, "explanation": msg,
                "decision": decision.model_dump()}

    # ------------------------------------------------------------------ helpers
    def _verify_claims(self, m: RunMachine, farm, ctx: dict) -> dict:
        inv = Investigator().run(m.farm_id, m.run_id, {"claim_texts": ctx["claim_texts"],
                                                        "state_version": farm.state_version})
        _save_result(inv)
        m.trace("agent:assas-investigator", "finding", {"findings": [f.summary for f in inv.findings],
                                                        "evidence_ids": inv.evidence_ids})
        verdicts = inv.data["verdicts"]
        with db.tx() as conn:  # backend service commits the verdict; the agent only proposed it
            for cid, v in verdicts.items():
                conn.execute("UPDATE external_claims SET status=?, evidence_ids_json=?, reasons_json=?, run_id=?"
                             " WHERE claim_id=?", (v["status"], db.j(v["evidence_ids"]), db.j(v["reasons"]), m.run_id, cid))
                conn.execute("UPDATE evidence SET status=? WHERE evidence_id=?", (v["status"], cid))
        return verdicts

    def _clarification(self, m: RunMachine, agent: str, r: Optional[SpecialistResult], blocking: bool,
                       text: Optional[dict] = None) -> None:
        if text is None:
            if agent == "nabat":
                text = {"darija": "3afak sowwer 3 wra9 mridin mn 9rib (l-fou9 w t-te7t) w 9ol lina wach l-b9a3 fihom dwayer "
                                  "wla nqat sghar, w wach f l-wra9 l-te7tanin wla l-jdad.",
                        "english": "Please photograph 3 affected leaves close-up (top and underside) and say whether the "
                                   "spots have rings or small dots, and whether lower or upper leaves are affected."}
            else:
                text = explain.clarify_water() if agent == "saqi" else {
                    "darija": "Khassna 3rd dyal chi mochtari jdid.", "english": "A current buyer offer is needed."}
        conn = db.connect()
        try:
            conn.execute("INSERT INTO clarifications VALUES (?,?,?,?,?,?,?,?,?)",
                         (db.new_id("CLAR"), m.run_id, m.farm_id, agent, text["darija"], text["english"], int(blocking),
                          "open", db.now()))
        finally:
            conn.close()
        m.trace("l-m3allem", "request_information", {"agent": agent, "blocking": blocking,
                                                     "missing": r.missing_information if r else None})

    def _nabat_changed(self, farm_id: str, new: SpecialistResult) -> bool:
        prev = db.row("SELECT body_json FROM specialist_results WHERE farm_id=? AND agent='nabat' AND run_id<>?"
                      " ORDER BY created_at DESC, rowid DESC LIMIT 1", (farm_id, new.run_id))
        has_plan = db.row("SELECT 1 AS x FROM plans WHERE farm_id=? AND status IN ('proposed','approved')", (farm_id,))
        if not prev or not has_plan:
            return True
        return SpecialistResult(**json.loads(prev["body_json"])).constraints != new.constraints

    def _propose(self, m: RunMachine, state_version: int, decision, plans, cons, msg, scenarios, results) -> str:
        sel = plans[decision.selected_option]
        hours = fixtures.demo_farm()["plan_validity_hours"]
        with db.tx() as conn:
            cur_v = conn.execute("SELECT state_version FROM farms WHERE farm_id=?", (m.farm_id,)).fetchone()[0]
            version = conn.execute("SELECT COALESCE(MAX(version),0)+1 FROM plans WHERE farm_id=?", (m.farm_id,)).fetchone()[0]
            plan_id = f"plan-{m.farm_id}-v{version}"
            content = {
                "plan_id": plan_id, "farm_id": m.farm_id, "version": version, "state_version": state_version,
                "run_id": m.run_id, "selected": sel.model_dump(), "ranking": decision.ranking,
                "rejected": decision.rejected, "outcomes": [o.model_dump() for o in decision.outcomes],
                "scenarios": scenarios, "constraints": cons.model_dump(),
                "remaining_cash_mad": decision.remaining_cash_mad, "remaining_water_m3": decision.remaining_water_m3,
                "evidence_ids": sel.evidence_ids, "explanation_darija": msg["darija"],
                "specialist_results": {k: v.result_id for k, v in results.items()},
            }
            h = content_hash(content)
            conn.execute("UPDATE plans SET status='superseded' WHERE farm_id=? AND status='proposed'", (m.farm_id,))
            created = datetime.now(timezone.utc).replace(microsecond=0)
            status = "proposed" if cur_v == state_version else "superseded"
            conn.execute("INSERT INTO plans VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                         (plan_id, m.farm_id, version, state_version, m.run_id, sel.option, db.j(content), h, status,
                          created.isoformat(), (created + timedelta(hours=hours)).isoformat(), db.j(msg)))
        m.trace("l-m3allem", "plan_versioned", {"plan_id": plan_id, "version": version, "content_hash": h,
                                                "state_version": state_version, "status": status})
        return plan_id
