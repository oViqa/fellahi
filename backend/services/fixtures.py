"""Read-only access to fixture inputs and curated knowledge (never computed outputs)."""
from __future__ import annotations

import json
from functools import lru_cache

from backend.config import FIXTURES_DIR, KNOWLEDGE_DIR


@lru_cache(maxsize=None)
def _load(path: str) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def demo_farm() -> dict:
    return _load(str(FIXTURES_DIR / "demo_farm.json"))


def plan_templates() -> dict:
    return _load(str(FIXTURES_DIR / "plans.json"))


def scenario_library() -> dict:
    return _load(str(FIXTURES_DIR / "scenarios.json"))


def weather() -> dict:
    return _load(str(FIXTURES_DIR / "weather.json"))


def offers() -> dict:
    return _load(str(FIXTURES_DIR / "offers.json"))


def tomato_knowledge() -> dict:
    return _load(str(KNOWLEDGE_DIR / "tomato_evidence.json"))


def official_sources() -> dict:
    return _load(str(KNOWLEDGE_DIR / "official_sources.json"))


def all_fixture_inputs() -> dict:
    """Everything shown in Mission Control under 'fixture inputs' (kept apart from outputs)."""
    return {
        "demo_farm": demo_farm(),
        "plans": plan_templates(),
        "scenarios": scenario_library(),
        "weather": weather(),
        "offers": offers(),
    }
