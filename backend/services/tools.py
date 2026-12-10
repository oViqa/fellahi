"""Tool handlers + argument schemas. Handlers are only reachable through the policy gateway."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Optional, Type

from pydantic import BaseModel, ConfigDict, Field

from backend.memory import db
from backend.services import fixtures, state
from backend.services.water import demand_breakdown


class Args(BaseModel):
    model_config = ConfigDict(extra="forbid")


class FarmArgs(Args):
    farm_id: str


class WaterCalcArgs(Args):
    et0_mm_daily: list[float] = Field(min_length=1, max_length=60)
    kc: float = Field(gt=0, le=2)
    rain_mm: float = Field(ge=0, le=1000)
    rain_effectiveness: float = Field(ge=0, le=1)
    soil_water_mm: float = Field(ge=0, le=500)
    area_ha: float = Field(gt=0, le=50)
    efficiency: float = Field(gt=0, le=1)


class CropEvidenceArgs(Args):
    crop: str
    tokens: list[str] = Field(max_length=200)


class OfficialSearchArgs(Args):
    query: str = Field(min_length=1, max_length=500)


class LedgerUpdateArgs(Args):
    farm_id: str
    delta_mad: float = Field(ge=-1_000_000, le=1_000_000)
    reason: str = Field(min_length=3, max_length=200)
    confirmed: bool


class NoArgs(Args):
    pass


# ------------------------------------------------------------------ handlers
def _read_state(a: FarmArgs) -> dict:
    f = state.get_farm(a.farm_id)
    return f.model_dump() if f else {}


def _weather(a: FarmArgs) -> dict:
    return fixtures.weather()


def _water_calc(a: WaterCalcArgs) -> dict:
    return demand_breakdown(a.et0_mm_daily, a.kc, a.rain_mm, a.rain_effectiveness, a.soil_water_mm, a.area_ha,
                            a.efficiency)


def _crop_evidence(a: CropEvidenceArgs) -> dict:
    kb = fixtures.tomato_knowledge()
    toks = {t.lower() for t in a.tokens}
    matches = []
    for e in kb["entries"]:
        hits = sorted(toks & {k.lower() for k in e["keywords"]})
        matches.append({**e, "matched_keywords": hits, "score": len(hits)})
    return {"entries": matches, "harvest_readiness": kb["harvest_readiness"]}


def _observations(a: FarmArgs) -> dict:
    obs = db.rows("SELECT evidence_id, value, collected_at, status FROM evidence WHERE farm_id=? AND kind='observation'"
                  " ORDER BY created_at, evidence_id", (a.farm_id,))
    return {"observations": obs}


def _ledger_read(a: FarmArgs) -> dict:
    f = state.get_farm(a.farm_id)
    claims = db.rows("SELECT claim_id, programme, amount_mad, status, evidence_ids_json FROM external_claims"
                     " WHERE farm_id=? ORDER BY created_at", (a.farm_id,))
    return {"confirmed_cash_mad": f.confirmed_cash_mad, "reserve_mad": f.reserve_mad,
            "evidence_ids": ["LEDGER-01", "RESERVE-01"], "claims": claims}


def _ledger_update(a: LedgerUpdateArgs) -> dict:
    if not a.confirmed:
        raise ValueError("unconfirmed ledger entries are not written")
    with db.tx() as conn:
        conn.execute("UPDATE farms SET confirmed_cash_mad=confirmed_cash_mad+? WHERE farm_id=?", (a.delta_mad, a.farm_id))
        ev = db.new_id("LEDGER")
        state.add_evidence(conn, ev, a.farm_id, "ledger_entry", "bookkeeping service", db.now(), "MAD", a.delta_mad,
                           a.reason, "confirmed", "permanent")
        info = state.bump_version(conn, a.farm_id, "confirmed ledger entry")
    return {"evidence_id": ev, **info}


def _offers(a: FarmArgs) -> dict:
    return {**fixtures.offers(), "demo_date": fixtures.demo_farm()["demo_date"],
            "harvest_start": fixtures.demo_farm()["planning_horizon"]["start"],
            "yields": {t["option"]: t["expected_yield_kg"] for t in fixtures.plan_templates()["templates"]}}


def _official_search(a: OfficialSearchArgs) -> dict:
    return fixtures.official_sources()


def _scenario_library(a: NoArgs) -> dict:
    return fixtures.scenario_library()


@dataclass(frozen=True)
class ToolSpec:
    name: str
    args_model: Type[Args]
    handler: Callable[[Any], Any]
    protected: bool = False          # mutates state
    farm_scoped: bool = True


TOOLS: dict[str, ToolSpec] = {t.name: t for t in [
    ToolSpec("farm.read_state", FarmArgs, _read_state),
    ToolSpec("weather.get_fixture", FarmArgs, _weather),
    ToolSpec("water.calc_demand", WaterCalcArgs, _water_calc, farm_scoped=False),
    ToolSpec("knowledge.crop_evidence", CropEvidenceArgs, _crop_evidence, farm_scoped=False),
    ToolSpec("observations.list", FarmArgs, _observations),
    ToolSpec("ledger.read", FarmArgs, _ledger_read),
    ToolSpec("ledger.update", LedgerUpdateArgs, _ledger_update, protected=True),
    ToolSpec("market.list_offers", FarmArgs, _offers),
    ToolSpec("official.search", OfficialSearchArgs, _official_search, farm_scoped=False),
    ToolSpec("scenario.library", NoArgs, _scenario_library, farm_scoped=False),
]}

# Least-privilege allowlist. Actor identity is bound server-side, never taken from a prompt or a request body.
POLICY: dict[str, set[str]] = {
    "agent:l-m3allem": {"farm.read_state"},
    "agent:saqi": {"farm.read_state", "weather.get_fixture", "water.calc_demand"},
    "agent:nabat": {"farm.read_state", "knowledge.crop_evidence", "observations.list", "weather.get_fixture"},
    "agent:mal": {"farm.read_state", "ledger.read", "official.search"},
    "agent:souk": {"farm.read_state", "market.list_offers"},
    "agent:l-khatar": {"farm.read_state", "scenario.library"},
    "agent:assas-investigator": {"official.search", "ledger.read"},
    "service:bookkeeping": {"ledger.read", "ledger.update"},
}


def tool_catalog() -> list[dict]:
    return [{"tool": t.name, "protected": t.protected, "farm_scoped": t.farm_scoped,
             "allowed_actors": sorted(a for a, tools in POLICY.items() if t.name in tools)} for t in TOOLS.values()]


def get_spec(name: str) -> Optional[ToolSpec]:
    return TOOLS.get(name)
