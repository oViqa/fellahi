"""SOUK - markets. Ranks dated synthetic offers by net MAD/kg and models plan proceeds."""
from __future__ import annotations

from datetime import date

from backend.agents.base import Agent, Finding, ProposedAction, fingerprint
from backend.schemas.models import FarmState, SpecialistResult
from backend.services import fixtures
from backend.services.market import modeled_proceeds, rank_offers


class Souk(Agent):
    name = "souk"

    def input_fingerprint(self, farm: FarmState, ctx_data: dict) -> str:
        o = fixtures.offers()
        return fingerprint({"offers": [(x["offer_id"], x["offered_at"], x["price_mad_per_kg"]) for x in o["offers"]],
                            "yields": [t["expected_yield_kg"] for t in fixtures.plan_templates()["templates"]],
                            "today": fixtures.demo_farm()["demo_date"],
                            "readiness": ctx_data.get("harvest_readiness")})

    def run(self, farm_id: str, run_id: str, ctx_data: dict) -> SpecialistResult:
        ctx = self.ctx(farm_id, run_id)
        farm = self.tool(ctx, "farm.read_state", {"farm_id": farm_id})
        m = self.tool(ctx, "market.list_offers", {"farm_id": farm_id})
        r = rank_offers(m["offers"], date.fromisoformat(m["demo_date"]), m["freshness_days"],
                        date.fromisoformat(m["harvest_start"]))
        findings, ev = [], [o["offer_id"] for o in m["offers"]]
        for i, o in enumerate(r["ranked"], 1):
            findings.append(Finding(type="offer_rank", unit="MAD/kg", value=o["net_mad_per_kg"], evidence_ids=[o["offer_id"]],
                                    summary=f"#{i} {o['offer_id']} ({o['buyer']}, {o['offered_at']}): "
                                            f"{o['price_mad_per_kg']} - transport {o['transport_mad_per_kg']} - "
                                            f"commission {o['commission_pct']}% = {o['net_mad_per_kg']:.3f} MAD/kg net "
                                            f"[{o['source_type']}]"))
        for o in r["excluded"]:
            findings.append(Finding(type="offer_excluded", evidence_ids=[o["offer_id"]],
                                    summary=f"{o['offer_id']} excluded: {'; '.join(o['excluded_reasons'])}"))
        if not r["ranked"]:
            return self.result(ctx, farm["state_version"], "needs_information", findings, ev,
                               missing_information=["a current buyer offer"], data={"best": None},
                               input_fingerprint=self.input_fingerprint(FarmState(**farm), ctx_data))
        best = r["ranked"][0]
        proceeds = {k: modeled_proceeds(v, best["net_mad_per_kg"]) for k, v in m["yields"].items()}
        findings.append(Finding(type="modeled_proceeds", unit="MAD", value=best["net_mad_per_kg"],
                                evidence_ids=[best["offer_id"]],
                                summary="Normal gross proceeds = expected yield x best net price: " +
                                        ", ".join(f"{k}: {m['yields'][k]:,} kg -> {v:,.0f} MAD" for k, v in proceeds.items())))
        return self.result(
            ctx, farm["state_version"], "ok", findings, ev,
            proposed_actions=[ProposedAction(type="contact_buyer", detail=f"Confirm price with {best['buyer']} (no binding sale)",
                                             params={"offer_id": best["offer_id"]})],
            data={"best_offer_id": best["offer_id"], "best_net_mad_per_kg": best["net_mad_per_kg"],
                  "proceeds_by_option": proceeds, "ranked": [o["offer_id"] for o in r["ranked"]],
                  "excluded": [o["offer_id"] for o in r["excluded"]]},
            input_fingerprint=self.input_fingerprint(FarmState(**farm), ctx_data))
