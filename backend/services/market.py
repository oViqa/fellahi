"""Deterministic market arithmetic used by SOUK."""
from __future__ import annotations

from datetime import date


def net_price_per_kg(offer: dict) -> float:
    p = float(offer["price_mad_per_kg"])
    return round(p - float(offer.get("transport_mad_per_kg", 0)) - p * float(offer.get("commission_pct", 0)) / 100, 4)


def rank_offers(offers: list[dict], today: date, freshness_days: int, harvest_start: date) -> dict:
    """Return fresh offers ranked by net MAD/kg, plus excluded ones with reasons."""
    ranked, excluded = [], []
    for o in offers:
        offered = date.fromisoformat(o["offered_at"])
        valid_until = date.fromisoformat(o["valid_until"])
        reasons = []
        if (today - offered).days > freshness_days:
            reasons.append(f"stale: offered {o['offered_at']} (> {freshness_days} days old)")
        if valid_until < harvest_start:
            reasons.append(f"expired before harvest window (valid until {o['valid_until']})")
        row = {**o, "net_mad_per_kg": net_price_per_kg(o), "source_type": "synthetic offer"}
        (excluded if reasons else ranked).append({**row, "excluded_reasons": reasons})
    ranked.sort(key=lambda r: (-r["net_mad_per_kg"], r["offer_id"]))
    return {"ranked": ranked, "excluded": excluded}


def modeled_proceeds(yield_kg: float, net_mad_per_kg: float) -> float:
    return round(yield_kg * net_mad_per_kg, 2)
