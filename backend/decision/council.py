"""Decision Council: hard-constraint filtering + robust (max-min) ranking. Pure, deterministic."""
from __future__ import annotations

from backend.decision.scenarios import effective_cap, scenario_gross
from backend.schemas.models import (CandidatePlan, CouncilDecision, DecisionConstraints, Scenario,
                                    ScenarioOutcome)

CHEMICAL_ACTION_TYPES = {"apply_chemical", "spray", "pesticide"}


def _static_violations(plan: CandidatePlan, c: DecisionConstraints) -> list[str]:
    """Constraints that do not depend on the scenario (checked inside every scenario anyway)."""
    v: list[str] = []
    if plan.cost_mad > c.spend_limit_mad:
        v.append(f"budget: cost {plan.cost_mad:,.0f} MAD > spend limit {c.spend_limit_mad:,.0f} MAD")
    if c.confirmed_cash_mad - plan.cost_mad < c.reserve_mad:
        v.append(f"cash_reserve: remaining cash {c.confirmed_cash_mad - plan.cost_mad:,.0f} MAD "
                 f"< reserve {c.reserve_mad:,.0f} MAD")
    types = [a.type for a in plan.actions]
    if c.forbid_chemical_without_diagnosis and any(t in CHEMICAL_ACTION_TYPES for t in types):
        v.append("crop_safety: chemical application without a confirmed diagnosis")
    if c.require_inspection and "inspect" not in types:
        v.append("crop_safety: NABAT requires an inspection step before other crop actions")
    unauthorized = sorted({t for t in types if t not in c.authorized_action_types})
    if unauthorized:
        v.append(f"authorization: action type(s) not authorized for in-app tasks: {', '.join(unauthorized)}")
    return v


def evaluate(plans: list[CandidatePlan], scenarios: list[Scenario],
             c: DecisionConstraints) -> CouncilDecision:
    if not scenarios:
        raise ValueError("at least one required scenario is needed")
    outcomes: list[ScenarioOutcome] = []
    rejected: dict[str, list[str]] = {}
    survivors: list[dict] = []

    for plan in plans:
        static = _static_violations(plan, c)
        plan_reasons: list[str] = []
        nets: list[tuple[float, str]] = []
        for s in scenarios:
            cap = effective_cap(s, c.current_water_m3)
            violations = list(static)
            if plan.water_m3 > cap:
                violations.append(f"water: needs {plan.water_m3:g} m3 > cap {cap:g} m3")
            gross = scenario_gross(plan, s) if not violations else None
            if not violations and gross is None:
                violations.append("assumption: no documented proceeds for this plan in this scenario")
            net = round(gross - plan.cost_mad, 2) if gross is not None else None
            feasible = not violations
            outcomes.append(ScenarioOutcome(plan_option=plan.option, scenario_id=s.scenario_id,
                                            water_cap_m3=cap, feasible=feasible, violations=violations,
                                            gross_mad=gross, cost_mad=plan.cost_mad, net_mad=net))
            if feasible:
                nets.append((net, s.scenario_id))
            else:
                for r in violations:
                    plan_reasons.append(f"[{s.scenario_id}] {r}")
        if plan_reasons:
            # de-duplicate while keeping order
            rejected[plan.option] = list(dict.fromkeys(plan_reasons))
        else:
            worst_net, worst_s = min(nets, key=lambda t: t[0])
            survivors.append({"option": plan.option, "worst_case_net_mad": worst_net,
                              "worst_scenario": worst_s, "water_m3": plan.water_m3,
                              "cost_mad": plan.cost_mad})

    # Rank by worst-case net (desc); ties broken by lower water, then lower cost, then option id.
    survivors.sort(key=lambda r: (-r["worst_case_net_mad"], r["water_m3"], r["cost_mad"], r["option"]))
    for i, r in enumerate(survivors, start=1):
        r["rank"] = i

    if not survivors:
        kinds: list[str] = []
        for reasons in rejected.values():
            for r in reasons:
                kind = r.split("] ", 1)[1].split(":", 1)[0]
                if kind not in kinds:
                    kinds.append(kind)
        return CouncilDecision(status="no_feasible_plan", selected_option=None, ranking=[],
                               rejected=rejected, outcomes=outcomes,
                               scenarios=[s.scenario_id for s in scenarios],
                               blocking_constraints=kinds)

    best = survivors[0]
    sel = next(p for p in plans if p.option == best["option"])
    return CouncilDecision(status="selected", selected_option=sel.option, ranking=survivors,
                           rejected=rejected, outcomes=outcomes,
                           scenarios=[s.scenario_id for s in scenarios],
                           remaining_cash_mad=round(c.confirmed_cash_mad - sel.cost_mad, 2),
                           remaining_water_m3=round(c.current_water_m3 - sel.water_m3, 3))
