"""MAL - finance. Spendable cash = confirmed cash - reserve. Unconfirmed claims never count."""
from __future__ import annotations

from backend.agents.base import Agent, Finding, ProposedAction, fingerprint
from backend.schemas.models import FarmState, SpecialistResult
from backend.services import fixtures


def spend_limit(confirmed_cash_mad: float, reserve_mad: float) -> float:
    return round(max(0.0, confirmed_cash_mad - reserve_mad), 2)


class Mal(Agent):
    name = "mal"

    def input_fingerprint(self, farm: FarmState, ctx_data: dict) -> str:
        return fingerprint({"cash": farm.confirmed_cash_mad, "reserve": farm.reserve_mad,
                            "costs": [t["cost_mad"] for t in fixtures.plan_templates()["templates"]],
                            "claims": ctx_data.get("claim_states", [])})

    def run(self, farm_id: str, run_id: str, ctx_data: dict) -> SpecialistResult:
        ctx = self.ctx(farm_id, run_id)
        farm = self.tool(ctx, "farm.read_state", {"farm_id": farm_id})
        ledger = self.tool(ctx, "ledger.read", {"farm_id": farm_id})
        limit = spend_limit(ledger["confirmed_cash_mad"], ledger["reserve_mad"])
        findings = [Finding(type="spend_limit", unit="MAD", value=limit, evidence_ids=ledger["evidence_ids"],
                            summary=f"Spend limit = confirmed cash {ledger['confirmed_cash_mad']:,.0f} - reserve "
                                    f"{ledger['reserve_mad']:,.0f} = {limit:,.0f} MAD.")]
        for t in fixtures.plan_templates()["templates"]:
            ok = t["cost_mad"] <= limit
            findings.append(Finding(type="plan_cost_check", unit="MAD", value=t["cost_mad"],
                                    summary=f"Plan {t['option']}: cost {t['cost_mad']:,} MAD "
                                            f"{'within' if ok else 'ABOVE'} spend limit {limit:,.0f} MAD."))
        actions, excluded = [], 0.0
        for c in ledger["claims"]:
            if c["status"] == "pending":
                actions.append(ProposedAction(type="request_verification", detail="Send claim to ASSAS Investigator",
                                              params={"claim_id": c["claim_id"]}))
            excluded += c["amount_mad"] or 0
            findings.append(Finding(
                type="external_funding_claim", unit="MAD", value=c["amount_mad"],
                evidence_ids=[c["claim_id"]],
                summary=f"Claim '{c['programme']}' ({c['amount_mad'] or 0:,.0f} MAD) status={c['status']}: "
                        "excluded from spendable funds (only confirmed, received funds count)."))
        state_ok = ledger["confirmed_cash_mad"] >= ledger["reserve_mad"]
        return self.result(
            ctx, farm["state_version"], "ok" if state_ok else "blocked", findings, ledger["evidence_ids"],
            proposed_actions=actions,
            constraints={"spend_limit_mad": limit, "confirmed_cash_mad": ledger["confirmed_cash_mad"],
                         "reserve_mad": ledger["reserve_mad"]},
            data={"claimed_funds_excluded_mad": excluded,
                  "pending_claims": [c["claim_id"] for c in ledger["claims"] if c["status"] == "pending"]},
            input_fingerprint=self.input_fingerprint(FarmState(**farm), ctx_data))
