"""Deterministic scenario calculator used by the Decision Council (L-KHATAR only selects)."""
from __future__ import annotations

from typing import Optional

from backend.schemas.models import CandidatePlan, Scenario


def effective_cap(scenario: Scenario, current_water_m3: float) -> float:
    """Scenario caps never exceed the current confirmed water."""
    if scenario.water_cap_m3 is None:
        return float(current_water_m3)
    return float(min(scenario.water_cap_m3, current_water_m3))


def scenario_gross(plan: CandidatePlan, scenario: Scenario) -> Optional[float]:
    """Modeled gross proceeds under the scenario's documented assumption, or None if unassessable."""
    if plan.option in scenario.gross_override_mad:
        return float(scenario.gross_override_mad[plan.option])
    if scenario.price_factor is None:
        return None
    return round(plan.normal_gross_mad * scenario.price_factor, 2)
