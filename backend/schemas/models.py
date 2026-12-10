"""Typed contracts shared by agents, decision engine, API and persistence."""
from __future__ import annotations

from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

AgentName = Literal["l-m3allem", "saqi", "nabat", "mal", "souk", "l-khatar", "assas-investigator"]
Mode = Literal["local_rules", "llm"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ---------------------------------------------------------------- farm state
class FarmState(Strict):
    farm_id: str
    name: str
    owner_id: str
    region: str
    crop: str
    area_ha: float = Field(gt=0)
    growth_stage: str
    water_m3: Optional[float] = Field(default=None, ge=0)
    water_source: str = "shared_quota"
    confirmed_cash_mad: float = Field(ge=0)
    reserve_mad: float = Field(ge=0)
    state_version: int = 1
    synthetic: bool = True


class FarmCreate(Strict):
    farm_id: str = Field(pattern=r"^[a-z0-9-]{3,32}$")
    name: str = Field(min_length=1, max_length=80)
    region: str = Field(min_length=1, max_length=60)
    crop: Literal["tomato"]
    area_ha: float = Field(gt=0, le=50)
    growth_stage: str = Field(min_length=1, max_length=30)
    water_m3: Optional[float] = Field(default=None, ge=0, le=100000)
    water_source: str = "shared_quota"
    confirmed_cash_mad: float = Field(ge=0, le=10_000_000)
    reserve_mad: float = Field(ge=0, le=10_000_000)


# ---------------------------------------------------------------- agent results
class Finding(Strict):
    type: str
    summary: str
    value: Optional[float | str | bool] = None
    unit: Optional[str] = None
    evidence_ids: list[str] = []


class ProposedAction(Strict):
    type: str
    detail: str
    params: dict[str, Any] = {}


class SpecialistResult(Strict):
    result_id: str
    run_id: str
    farm_id: str
    agent: AgentName
    state_version: int
    status: Literal["ok", "needs_information", "blocked"]
    findings: list[Finding]
    evidence_ids: list[str]
    missing_information: list[str] = []
    proposed_actions: list[ProposedAction] = []
    constraints: dict[str, Any] = {}
    data: dict[str, Any] = {}          # structured, machine-readable outputs for downstream stages
    input_fingerprint: str = ""        # hash of the inputs this result depends on (for reuse)
    reused_from_run: Optional[str] = None
    mode: Mode = "local_rules"


# ---------------------------------------------------------------- plans & decisions
class PlanAction(Strict):
    type: str
    title: str
    title_en: str


class CandidatePlan(Strict):
    option: str
    name: str
    water_m3: float = Field(ge=0)
    cost_mad: float = Field(ge=0)
    expected_yield_kg: float = Field(ge=0)
    normal_gross_mad: float = Field(ge=0)
    irrigation_strategy: str
    actions: list[PlanAction]
    evidence_ids: list[str] = []


class Scenario(Strict):
    scenario_id: str
    name: str
    water_cap_m3: Optional[float]
    price_factor: Optional[float]
    gross_override_mad: dict[str, float] = {}
    applies_when: str
    assumption: str


class ScenarioOutcome(Strict):
    plan_option: str
    scenario_id: str
    water_cap_m3: float
    feasible: bool
    violations: list[str]
    gross_mad: Optional[float]
    cost_mad: float
    net_mad: Optional[float]


class DecisionConstraints(Strict):
    current_water_m3: float
    spend_limit_mad: float
    confirmed_cash_mad: float
    reserve_mad: float
    authorized_action_types: list[str]
    forbid_chemical_without_diagnosis: bool = True
    require_inspection: bool = False


class CouncilDecision(Strict):
    status: Literal["selected", "no_feasible_plan"]
    selected_option: Optional[str]
    ranking: list[dict[str, Any]]           # [{option, worst_case_net_mad, worst_scenario}]
    rejected: dict[str, list[str]]          # option -> reasons
    outcomes: list[ScenarioOutcome]
    scenarios: list[str]
    blocking_constraints: list[str] = []
    remaining_cash_mad: Optional[float] = None
    remaining_water_m3: Optional[float] = None


# ---------------------------------------------------------------- API inputs
class EventIn(Strict):
    type: Literal["crop_report", "external_claim", "water_update", "observation"]
    text: Optional[str] = Field(default=None, max_length=2000)
    payload: dict[str, Any] = {}
    idempotency_key: str = Field(min_length=4, max_length=100)


class ApprovalIn(Strict):
    content_hash: str = Field(min_length=64, max_length=64)
    state_version: int
    idempotency_key: str = Field(min_length=4, max_length=100)


class WaterUpdatePayload(Strict):
    new_water_m3: float = Field(ge=0, le=100000)
    source: str = Field(min_length=3, max_length=200)
    confirmed: bool

    @field_validator("confirmed")
    @classmethod
    def must_be_confirmed(cls, v: bool) -> bool:
        if not v:
            raise ValueError("only confirmed water updates change farm state")
        return v
