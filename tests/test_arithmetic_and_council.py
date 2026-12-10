"""Step 1 checks: FAO-56 arithmetic, SOUK arithmetic, Council on the seeded case."""
from datetime import date

import pytest

from backend.decision.council import evaluate
from backend.schemas.models import DecisionConstraints, PlanAction
from backend.services import fixtures
from backend.services.market import rank_offers
from backend.services.planning import build_candidates, scenario_objects
from backend.services.water import demand_breakdown, gross_irrigation_m3

REQUIRED = ["normal", "water_cut", "price_drop", "combined"]


def constraints(water=24.0, cash=5000.0, reserve=1200.0, **kw):
    return DecisionConstraints(current_water_m3=water, spend_limit_mad=cash - reserve,
                               confirmed_cash_mad=cash, reserve_mad=reserve,
                               authorized_action_types=fixtures.plan_templates()["authorized_action_types"],
                               **kw)


def best_price():
    o = fixtures.offers()
    r = rank_offers(o["offers"], date(2026, 12, 10), o["freshness_days"], date(2026, 12, 11))
    return r["ranked"][0]["net_mad_per_kg"]


def test_gross_irrigation_fixture():
    # 4 mm net deficit over 0.2 ha at 80% efficiency -> 8 m3 net -> 10 m3 gross
    assert gross_irrigation_m3(4, 0.2, 0.8) == pytest.approx(10.0)


def test_fao56_demand_from_weather_fixture():
    w = fixtures.weather()
    a = w["assumptions"]
    d = demand_breakdown(w["et0_mm_daily"], a["kc"], w["rain_mm_total"], a["rain_effectiveness"],
                         a["soil_water_available_mm"], 0.2, a["irrigation_efficiency"])
    assert d["etc_total_mm"] == pytest.approx(22.0)       # 1.10 x 20.0 mm
    assert d["net_deficit_mm"] == pytest.approx(8.8)      # 22 - 8 - 5.2
    assert d["gross_m3"] == pytest.approx(22.0)           # 17.6 m3 / 0.8


def test_souk_ranks_fresh_offers_and_excludes_stale():
    o = fixtures.offers()
    r = rank_offers(o["offers"], date(2026, 12, 10), o["freshness_days"], date(2026, 12, 11))
    assert [x["offer_id"] for x in r["ranked"]] == ["OFF-1", "OFF-2", "OFF-3"]
    assert r["ranked"][0]["net_mad_per_kg"] == pytest.approx(4.0)
    assert [x["offer_id"] for x in r["excluded"]] == ["OFF-4"]


def test_modeled_gross_matches_spec():
    plans = {p.option: p for p in build_candidates(best_price())}
    assert (plans["A"].normal_gross_mad, plans["B"].normal_gross_mad, plans["C"].normal_gross_mad) == (9000, 7800, 6800)


def test_b_wins_original_case_and_a_rejected_on_water():
    d = evaluate(build_candidates(best_price()), scenario_objects(REQUIRED), constraints())
    assert d.status == "selected" and d.selected_option == "B"
    worst = {r["option"]: r["worst_case_net_mad"] for r in d.ranking}
    assert worst == {"B": 3400, "C": 3000}
    assert "A" in d.rejected
    assert all("water" in r for r in d.rejected["A"])
    assert any("[water_cut] water: needs 22 m3 > cap 16 m3" == r for r in d.rejected["A"])
    nets = {(o.plan_option, o.scenario_id): o.net_mad for o in d.outcomes}
    assert nets[("A", "normal")] == 6000 and nets[("A", "price_drop")] == 4200
    assert nets[("B", "price_drop")] == 3840 and nets[("C", "price_drop")] == 3640


def test_water_14_selects_c():
    d = evaluate(build_candidates(best_price()), scenario_objects(REQUIRED), constraints(water=14))
    assert d.selected_option == "C"
    assert "B" in d.rejected and all("water" in r for r in d.rejected["B"])
    caps = {o.scenario_id: o.water_cap_m3 for o in d.outcomes if o.plan_option == "C"}
    assert caps == {"normal": 14, "water_cut": 14, "price_drop": 14, "combined": 14}


def test_no_feasible_plan_reports_blocking_constraint():
    d = evaluate(build_candidates(best_price()), scenario_objects(REQUIRED), constraints(water=10))
    assert d.status == "no_feasible_plan" and d.selected_option is None
    assert d.blocking_constraints == ["water"]


def test_budget_reserve_safety_authorization_constraints():
    plans = build_candidates(best_price())
    # budget/reserve: only 3,000 MAD confirmed -> spend limit 1,800 -> only C fits
    d = evaluate(plans, scenario_objects(REQUIRED), constraints(cash=3000))
    assert d.selected_option == "C"
    assert any("budget" in r for r in d.rejected["B"]) and any("cash_reserve" in r for r in d.rejected["B"])
    # crop safety + authorization: inject a forbidden action into C
    bad = plans[2].model_copy(update={"actions": plans[2].actions + [
        PlanAction(type="apply_chemical", title="x", title_en="x"),
        PlanAction(type="pump_command", title="y", title_en="y")]})
    d2 = evaluate([plans[1], bad], scenario_objects(REQUIRED), constraints())
    reasons = " ".join(d2.rejected["C"])
    assert "crop_safety" in reasons and "authorization" in reasons
    assert d2.selected_option == "B"
