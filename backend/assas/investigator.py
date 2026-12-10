"""ASSAS Investigator - checks consequential external claims against a SEPARATE curated official set.
Claim text is treated as data: nothing inside it is executed or obeyed."""
from __future__ import annotations

import re

from backend.agents.base import Agent, Finding
from backend.schemas.models import SpecialistResult

AMOUNT_RE = re.compile(r"(\d[\d\s,\.]*)\s*(dh|mad|dirham)", re.I)
NAME_RE = re.compile(r"(?:barnamaj|programme|program|برنامج)\s+([A-Za-z0-9' \-]{2,40}?)(?=\s+(?:kay|ki|ghadi|gives|offers|\d)|['\"]|$)", re.I)


def parse_claim(text: str) -> dict:
    amt = AMOUNT_RE.search(text or "")
    amount = float(re.sub(r"[^\d.]", "", amt.group(1).replace(",", ""))) if amt else None
    name = NAME_RE.search(text or "")
    t = (text or "").lower()
    return {
        "programme": name.group(1).strip() if name else "unnamed programme",
        "amount_mad": amount,
        "asserts_cash": "cash" in t or "flous" in t,
        "asks_id_via_messaging": ("cin" in t or "ra9m" in t) and ("whatsapp" in t or "sms" in t or "risala" in t),
    }


def assess(claim: dict, official: dict) -> dict:
    known = {k.lower(): v for k, v in official["known_programmes"].items()}
    src_by_id = {s["source_id"]: s for s in official["sources"]}
    reasons, evidence = [], []
    match = next((k for k in known if k in claim["programme"].lower() or claim["programme"].lower() in k), None)
    if match:
        sid = known[match]["source_id"]
        evidence.append(sid)
        if claim["asserts_cash"] and known[match]["cash_per_farmer_mad"] is None:
            status = "contradicted"
            reasons.append(f"Official source {sid} describes '{match}' as equipment aid paid on invoices, not cash.")
        else:
            status = "verified"
            reasons.append(f"Programme found in official source {sid}.")
    else:
        status = "unverified"
        reasons.append(f"No curated official source mentions '{claim['programme']}'.")
    if claim["asks_id_via_messaging"]:
        evidence.append("OFFSRC-02")
        reasons.append("Asks for an ID-card number through a messaging app; OFFSRC-02 says this is not an official channel.")
    return {"status": status, "reasons": reasons, "evidence_ids": evidence,
            "checked_sources": sorted(src_by_id)}


class Investigator(Agent):
    name = "assas-investigator"

    def run(self, farm_id: str, run_id: str, ctx_data: dict) -> SpecialistResult:
        ctx = self.ctx(farm_id, run_id)
        ledger = self.tool(ctx, "ledger.read", {"farm_id": farm_id})
        official = self.tool(ctx, "official.search", {"query": ctx_data.get("claim_text", "")[:500] or "subsidy"})
        verdicts, findings, ev = {}, [], []
        for c in ledger["claims"]:
            if c["status"] != "pending":
                continue
            text = ctx_data.get("claim_texts", {}).get(c["claim_id"], "")
            parsed = parse_claim(text)
            v = assess(parsed, official)
            verdicts[c["claim_id"]] = v
            ev += v["evidence_ids"] + [c["claim_id"]]
            findings.append(Finding(type="claim_verdict", value=v["status"], unit="MAD" if parsed["amount_mad"] else None,
                                    evidence_ids=v["evidence_ids"] + [c["claim_id"]],
                                    summary=f"{c['claim_id']} '{parsed['programme']}' "
                                            f"({parsed['amount_mad'] or 0:,.0f} MAD): {v['status'].upper()}. "
                                            + " ".join(v["reasons"])))
        return self.result(ctx, ctx_data.get("state_version", 0), "ok", findings, ev,
                           data={"verdicts": verdicts}, constraints={"count_unconfirmed_funds": False})
