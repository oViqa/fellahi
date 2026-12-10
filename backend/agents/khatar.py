"""L-KHATAR - selects applicable stress scenarios from the fixed library. It does not compute outcomes."""
from __future__ import annotations

from backend.agents.base import Agent, Finding
from backend.schemas.models import SpecialistResult


class Khatar(Agent):
    name = "l-khatar"

    def run(self, farm_id: str, run_id: str, ctx_data: dict) -> SpecialistResult:
        ctx = self.ctx(farm_id, run_id)
        farm = self.tool(ctx, "farm.read_state", {"farm_id": farm_id})
        lib = self.tool(ctx, "scenario.library", {})["library"]
        facts = {
            "always": True,
            "water_source_is_quota": farm["water_source"] == "shared_quota",
            "plan_includes_sale": bool(ctx_data.get("plans_include_sale", True)),
            "forecast_rain_mm_at_least_30": float(ctx_data.get("forecast_rain_mm", 0)) >= 30,
        }
        facts["water_source_is_quota_and_plan_includes_sale"] = facts["water_source_is_quota"] and facts["plan_includes_sale"]
        selected, findings = [], []
        for s in lib:
            ok = facts.get(s["applies_when"], False)
            if ok:
                selected.append(s["scenario_id"])
            findings.append(Finding(type="scenario_selected" if ok else "scenario_skipped", value=s["scenario_id"],
                                    summary=f"{s['name']}: {'selected' if ok else 'skipped'} "
                                            f"(rule '{s['applies_when']}' = {ok}). Assumption: {s['assumption']}"))
        return self.result(ctx, farm["state_version"], "ok", findings, [], data={"selected": selected, "facts": facts},
                           constraints={"required_scenarios": selected})
