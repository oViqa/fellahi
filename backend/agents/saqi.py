"""SAQI - water. FAO-56 demand vs. confirmed available water."""
from __future__ import annotations

from backend.agents.base import Agent, Finding, ProposedAction, fingerprint
from backend.schemas.models import FarmState, SpecialistResult
from backend.services import fixtures


class Saqi(Agent):
    name = "saqi"

    def input_fingerprint(self, farm: FarmState, ctx_data: dict) -> str:
        return fingerprint({"water": farm.water_m3, "area": farm.area_ha, "stage": farm.growth_stage,
                            "weather": fixtures.weather()["evidence_id"]})

    def run(self, farm_id: str, run_id: str, ctx_data: dict) -> SpecialistResult:
        ctx = self.ctx(farm_id, run_id)
        farm = self.tool(ctx, "farm.read_state", {"farm_id": farm_id})
        wx = self.tool(ctx, "weather.get_fixture", {"farm_id": farm_id})
        a = wx["assumptions"]
        demand = self.tool(ctx, "water.calc_demand", {
            "et0_mm_daily": wx["et0_mm_daily"], "kc": a["kc"], "rain_mm": wx["rain_mm_total"],
            "rain_effectiveness": a["rain_effectiveness"], "soil_water_mm": a["soil_water_available_mm"],
            "area_ha": farm["area_ha"], "efficiency": a["irrigation_efficiency"]})
        quota_ev = ctx_data.get("water_evidence_id", "WATER-QUOTA-01")
        ev = [wx["evidence_id"], "CROP-01", quota_ev]
        findings = [Finding(
            type="water_demand", unit="m3", value=demand["gross_m3"], evidence_ids=[wx["evidence_id"], "CROP-01"],
            summary=(f"ETc = Kc {demand['kc']} x ET0 {demand['et0_total_mm']} mm = {demand['etc_total_mm']} mm; "
                     f"minus effective rain {demand['effective_rain_mm']} mm and soil water {demand['soil_water_mm']} mm "
                     f"-> net deficit {demand['net_deficit_mm']} mm = {demand['net_m3']} m3 over {farm['area_ha']} ha; "
                     f"/ efficiency {demand['efficiency']} -> gross {demand['gross_m3']} m3 for "
                     f"{wx['horizon_days']} days."))]
        f_obj = FarmState(**farm)
        common = dict(input_fingerprint=self.input_fingerprint(f_obj, ctx_data),
                      data={"demand": demand, "assumptions": a, "horizon_days": wx["horizon_days"],
                            "available_water_m3": farm["water_m3"]})
        if farm["water_m3"] is None:
            return self.result(ctx, farm["state_version"], "blocked", findings, ev,
                               missing_information=["available_water_m3"],
                               constraints={}, **common)
        cap = float(farm["water_m3"])
        findings.append(Finding(type="water_available", unit="m3", value=cap, evidence_ids=[quota_ev],
                                summary=f"Confirmed water for the horizon: {cap:g} m3 (source {quota_ev})."))
        if demand["gross_m3"] > cap:
            findings.append(Finding(type="water_shortfall", unit="m3", value=round(demand["gross_m3"] - cap, 3),
                                    summary=f"Full demand exceeds available water by {demand['gross_m3'] - cap:.1f} m3: "
                                            "only deficit-irrigation plans can fit.", evidence_ids=[quota_ev]))
        for t in fixtures.plan_templates()["templates"]:
            share = t["water_m3"] / demand["gross_m3"] if demand["gross_m3"] else 0
            findings.append(Finding(type="plan_water_check", unit="m3", value=t["water_m3"],
                                    summary=f"Plan {t['option']}: {t['water_m3']} m3 = {share:.0%} of modeled demand; "
                                            f"{'fits' if t['water_m3'] <= cap else 'EXCEEDS'} the {cap:g} m3 cap.",
                                    evidence_ids=[quota_ev]))
        return self.result(
            ctx, farm["state_version"], "ok", findings, ev,
            missing_information=["last_irrigation_volume (assumed covered by soil-water estimate)"],
            constraints={"water_cap_m3": cap},
            proposed_actions=[ProposedAction(type="propose_schedule", detail="Morning drip irrigation, split daily",
                                             params={"full_demand_m3": demand["gross_m3"], "cap_m3": cap})],
            **common)
