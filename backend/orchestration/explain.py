"""Farmer-facing Darija (Latin script) + English gloss, built only from computed backend values.
Wording should be validated with native speakers before any pilot."""
from __future__ import annotations

import re
from typing import Optional

from backend.agents import llm
from backend.schemas.models import CandidatePlan, CouncilDecision

NAMES = {"A": "plan l-intaj", "B": "plan l-mizan", "C": "plan l-7dar"}
SCEN_DA = {"normal": "l-7ala l-3adiya", "water_cut": "n9s l-ma", "price_drop": "taman tay7 20%",
           "combined": "n9s l-ma + taman tay7", "rain_surplus": "chta bzzaf"}
SCEN_EN = {"normal": "normal conditions", "water_cut": "water cut", "price_drop": "20% price drop",
           "combined": "combined shock", "rain_surplus": "rain surplus"}


def _n(x: float) -> str:
    return f"{x:,.0f}" if abs(x - round(x)) < 1e-9 else f"{x:,.1f}"


def _rejection_lines(decision: CouncilDecision, plans: dict[str, CandidatePlan], limit: float):
    da, en = [], []
    for opt, reasons in decision.rejected.items():
        p = plans[opt]
        water = [o for o in decision.outcomes if o.plan_option == opt and any(v.startswith("water") for v in o.violations)]
        if water:
            cap = min(o.water_cap_m3 for o in water)
            scen = min(water, key=lambda o: o.water_cap_m3).scenario_id
            if scen == "normal":
                da.append(f"Plan {opt} t7iyed: kaykhess {_n(p.water_m3)} m3 w l-ma li kayn daba ghir {_n(cap)} m3.")
                en.append(f"Plan {opt} rejected: needs {_n(p.water_m3)} m3 but only {_n(cap)} m3 is available now.")
            else:
                da.append(f"Plan {opt} t7iyed: kaykhess {_n(p.water_m3)} m3 w l-ma ghadi ykoun ghir {_n(cap)} m3 ila {SCEN_DA[scen]}.")
                en.append(f"Plan {opt} rejected: needs {_n(p.water_m3)} m3 but only {_n(cap)} m3 is available under {SCEN_EN[scen]}.")
        elif any("budget" in r or "cash_reserve" in r for r in reasons):
            da.append(f"Plan {opt} t7iyed: kaykallef {_n(p.cost_mad)} DH, kter mn {_n(limit)} DH li tqder tsref.")
            en.append(f"Plan {opt} rejected: costs {_n(p.cost_mad)} MAD, above the {_n(limit)} MAD spend limit.")
        else:
            da.append(f"Plan {opt} t7iyed: ma kay7tarmch chrout s-salama wla t-trkhis.")
            en.append(f"Plan {opt} rejected: violates crop-safety or authorization rules.")
    return da, en


def selected(decision: CouncilDecision, plans: dict[str, CandidatePlan], mal: dict, nabat: Optional[dict],
             water_change: Optional[dict]) -> dict:
    o = decision.selected_option
    p = plans[o]
    limit, cash, reserve = mal["spend_limit_mad"], mal["confirmed_cash_mad"], mal["reserve_mad"]
    best = decision.ranking[0]
    da = [f"Nnsa7ek b plan {o} ({NAMES.get(o, o)}): {_n(p.water_m3)} m3 dyal l-ma w {_n(p.cost_mad)} DH dyal l-masarif."]
    en = [f"Recommended: plan {o} ({p.name}): {_n(p.water_m3)} m3 of water and {_n(p.cost_mad)} MAD of costs."]
    if water_change:
        old = water_change.get("old_water_m3")
        old_da = f"kan {_n(old)} m3" if old is not None else "ma kanch m3rouf"
        old_en = f"was {_n(old)} m3" if old is not None else "previously unknown"
        da.insert(0, f"Tbeddel l-ma: wella {_n(water_change['new_water_m3'])} m3 ({old_da}). "
                     "Ay plan 9dim t7iyed w khass mwaf9a jdida.")
        en.insert(0, f"Water changed: now {_n(water_change['new_water_m3'])} m3 ({old_en}). "
                     "Any previous plan is invalidated; this one needs a fresh approval.")
    rda, ren = _rejection_lines(decision, plans, limit)
    da += rda
    en += ren
    line_da = (f"F a9bah 7ala ({SCEN_DA[best['worst_scenario']]}), plan {o} kaybqa lik ~{_n(best['worst_case_net_mad'])} DH")
    line_en = (f"In its worst case ({SCEN_EN[best['worst_scenario']]}), plan {o} still leaves ~{_n(best['worst_case_net_mad'])} MAD net")
    if len(decision.ranking) > 1:
        sec = decision.ranking[1]
        line_da += f", w plan {sec['option']} kaybqa lih ghir {_n(sec['worst_case_net_mad'])} DH."
        line_en += f", versus {_n(sec['worst_case_net_mad'])} MAD for plan {sec['option']}."
    else:
        line_da += "."
        line_en += "."
    da.append(line_da)
    en.append(line_en)
    da.append(f"L-flous li tqder tsref: {_n(limit)} DH ({_n(cash)} mt2akda - {_n(reserve)} d l-i7tiyat).")
    en.append(f"Spendable cash: {_n(limit)} MAD ({_n(cash)} confirmed - {_n(reserve)} reserve).")
    if nabat and nabat.get("uncertainty") in ("high", "very_high"):
        da.append("L-b9a3 f l-wra9 ma zal ma wad7inch: 3afak sowwer 3 wra9 mn 9rib (l-fou9 w t-te7t). "
                  "Ma t-rech 7ta dwa 9bel ma yt2akked t-tachkhis.")
        en.append("The leaf spots are still unclear: please photograph 3 leaves close-up (top and underside). "
                  "Do not spray anything before a confirmed diagnosis.")
    da.append("Wach katwafe9 3la had l-plan?")
    en.append("Do you approve this plan?")
    return _finish(" ".join(da), " ".join(en), o)


def no_plan(decision: CouncilDecision, water_change: Optional[dict]) -> dict:
    kinds = ", ".join(decision.blocking_constraints)
    da = (f"Ma l9ina 7ta plan kay7tarem l-chrout ({kinds}). "
          "3afak 3tina ch7al dyal l-ma mt2akked 3ndek, wla wach tqder tzid chi flous mt2akda; "
          "wla tsel b l-mostachar l-fla7i. Ma ghadi n9tar7ou walou bla ma n7tarmo had l-7doud.")
    en = (f"No plan satisfies the hard constraints ({kinds}). Please confirm available water or additional confirmed "
          "funds, or contact an agricultural adviser. Constraints are never relaxed silently.")
    if water_change:
        da = f"Tbeddel l-ma: wella {_n(water_change['new_water_m3'])} m3. " + da
        en = f"Water changed to {_n(water_change['new_water_m3'])} m3. " + en
    return {"darija": da, "english": en, "mode": "local_rules"}


def claim(verdicts: dict, limit: float) -> dict:
    statuses = {v["status"] for v in verdicts.values()} or {"unverified"}
    st = "/".join(sorted(statuses))
    da = (f"Had l-barnamaj ma t2akkednach mnno f l-masadir r-rasmiya li 3ndna ({st}). "
          f"Ma 7sbnach had l-flous: l-flous li tqder tsref ba9in {_n(limit)} DH. "
          "Ma tsift ra9m l-CIN f WhatsApp; sowwel l-mektab l-fla7i.")
    en = (f"This programme could not be confirmed in our curated official sources ({st}). The money is NOT counted: "
          f"spendable cash stays {_n(limit)} MAD. Do not send your ID number over WhatsApp; ask the agricultural office.")
    return {"darija": da, "english": en, "mode": "local_rules"}


def clarify_water() -> dict:
    return {"darija": "Ch7al dyal l-ma (m3) mt2akked 3ndek l had l-10 ayyam? Bla had l-ma3louma ma n9drouch n9tar7ou plan.",
            "english": "How much water (m3) is confirmed for the next 10 days? Without it no binding plan can be proposed.",
            "mode": "local_rules"}


def _finish(da: str, en: str, letter: str) -> dict:
    allowed = set(re.findall(r"(?<![A-Za-z0-9])\d[\d,\.]*(?![A-Za-z0-9])", da))
    better = llm.rephrase_explanation(da, allowed, letter)
    if better:
        return {"darija": better, "english": en, "mode": "llm", "template_darija": da}
    return {"darija": da, "english": en, "mode": "local_rules"}
