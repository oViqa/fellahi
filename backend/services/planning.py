"""Candidate-plan assembly and scenario selection helpers (deterministic)."""
from __future__ import annotations

from backend.schemas.models import CandidatePlan, PlanAction, Scenario
from backend.services import fixtures
from backend.services.market import modeled_proceeds


def build_candidates(best_net_mad_per_kg: float, evidence_ids: list[str] | None = None,
                     templates: list[dict] | None = None) -> list[CandidatePlan]:
    templates = templates if templates is not None else fixtures.plan_templates()["templates"]
    out = []
    for t in templates:
        out.append(CandidatePlan(
            option=t["option"], name=t["name"], water_m3=t["water_m3"], cost_mad=t["cost_mad"],
            expected_yield_kg=t["expected_yield_kg"],
            normal_gross_mad=modeled_proceeds(t["expected_yield_kg"], best_net_mad_per_kg),
            irrigation_strategy=t["irrigation_strategy"],
            actions=[PlanAction(**a) for a in t["actions"]],
            evidence_ids=list(evidence_ids or []),
        ))
    return out


def scenario_objects(ids: list[str] | None = None) -> list[Scenario]:
    lib = fixtures.scenario_library()["library"]
    objs = [Scenario(**s) for s in lib]
    return objs if ids is None else [s for s in objs if s.scenario_id in ids]
