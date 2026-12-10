"""NABAT - agronomy. Symptom investigation with explicit uncertainty + harvest readiness.
Never a definitive diagnosis, never a chemical dosage."""
from __future__ import annotations

import re

from backend.agents.base import Agent, Finding, ProposedAction, fingerprint
from backend.agents import llm
from backend.schemas.models import FarmState, SpecialistResult

SYMPTOM_WORDS = {"b9a3", "nqat", "n9at", "kehla", "k7la", "sefra", "sfer", "sfar", "yabsa", "dwayer", "7l9at",
                 "mfazzga", "ftir", "byed", "rmadi", "spots", "taches", "wra9", "wraq", "l-wra9"}
SPECIFIC_WORDS = {"dwayer", "7l9at", "rings", "sghar", "kbar", "ftir", "rmadi", "byed", "mfazzga"}

INSPECTION_STEPS = [
    ("Sowwer 3 wra9 mridin mn 9rib, l-fou9 w t-te7t, f d-daw dyal n-nhar",
     "Photograph 3 affected leaves close-up, top and underside, in daylight"),
    ("Chouf wach l-b9a3 fihom dwayer (7l9at) wla nqat sghar b wst byed",
     "Check whether spots show concentric rings or small pale-centred dots"),
    ("Chouf wach bdat f l-wra9 l-te7tanin (l-9dam) wla l-jdad",
     "Note whether lower (older) or upper (new) leaves are affected"),
    ("Chouf t-te7t dyal l-wr9a f s-sba7: wach kayn chi ftir byed?",
     "Check leaf undersides in the morning for white fuzzy growth"),
    ("Ma t-rech 7ta dwa 9bel ma yt2akked t-tachkhis m3a mostachar fla7i",
     "Do not spray anything before a confirmed diagnosis with an adviser"),
]


def tokenize(text: str) -> list[str]:
    t = text.lower().replace("'", " ")
    toks = re.findall(r"[a-z0-9\-]+", t)
    out = set()
    for w in toks:
        out.add(w)
        if w.startswith("l-"):
            out.add(w[2:])
    return sorted(out)


class Nabat(Agent):
    name = "nabat"

    def input_fingerprint(self, farm: FarmState, ctx_data: dict) -> str:
        return fingerprint({"obs": ctx_data.get("observation_ids", []), "stage": farm.growth_stage})

    def run(self, farm_id: str, run_id: str, ctx_data: dict) -> SpecialistResult:
        ctx = self.ctx(farm_id, run_id)
        farm = self.tool(ctx, "farm.read_state", {"farm_id": farm_id})
        obs = self.tool(ctx, "observations.list", {"farm_id": farm_id})["observations"]
        text = " ".join(o["value"] for o in obs)
        obs_ids = [o["evidence_id"] for o in obs]
        mode = "local_rules"
        tokens = tokenize(text)
        extracted = llm.extract_symptoms(text) if text else None   # optional, schema-validated
        if extracted:
            mode = "llm"
            tokens = sorted(set(tokens) | set(extracted["keywords"]))
        kb = self.tool(ctx, "knowledge.crop_evidence", {"crop": farm["crop"], "tokens": tokens})
        hyps = sorted([e for e in kb["entries"] if e["hypothesis"] != "safety_rule" and e["score"] > 0],
                      key=lambda e: (-e["score"], e["evidence_id"]))
        symptom_hits = set(tokens) & SYMPTOM_WORDS
        specific = set(tokens) & SPECIFIC_WORDS
        findings: list[Finding] = []
        ev = obs_ids + ["KB-TOM-SAFE", kb["harvest_readiness"]["evidence_id"]]
        if not symptom_hits:
            status = "needs_information"
            uncertainty = "very_high"
            findings.append(Finding(type="symptom_report", summary="No recognisable crop symptom in the report.",
                                    value="insufficient", evidence_ids=obs_ids))
        else:
            top = hyps[0]["score"] if hyps else 0
            second = hyps[1]["score"] if len(hyps) > 1 else 0
            vague = not specific or (top - second) <= 1
            uncertainty = "high" if vague else "medium"
            status = "needs_information" if vague else "ok"
            for h in hyps[:3]:
                ev.append(h["evidence_id"])
                findings.append(Finding(type="hypothesis", value=h["hypothesis"], evidence_ids=[h["evidence_id"]],
                                        summary=f"{h['label']} (matched: {', '.join(h['matched_keywords'])}). "
                                                f"Check: {h['distinguishing_check']}"))
            findings.append(Finding(type="uncertainty", value=uncertainty, evidence_ids=obs_ids,
                                    summary=("Report is too vague to separate hypotheses; no diagnosis is made."
                                             if vague else "Signs point to some hypotheses more than others; "
                                             "still not a diagnosis - confirm with an adviser.")))
        hr = kb["harvest_readiness"]
        findings.append(Finding(type="harvest_readiness", value="breaker_stage_within_7_days",
                                summary=hr["rule"], evidence_ids=[hr["evidence_id"]]))
        findings.append(Finding(type="safety", value="no_chemical_without_diagnosis", evidence_ids=["KB-TOM-SAFE"],
                                summary="No chemical product or dosage is proposed by FELLAH AI."))
        missing = []
        if status == "needs_information":
            missing = ["close_up_photo_both_leaf_sides", "spot_pattern (rings vs small pale dots)",
                       "which_leaves_affected (lower/upper)", "spread_speed_last_3_days"]
        actions = [ProposedAction(type="inspect", detail=en, params={"darija": d}) for d, en in INSPECTION_STEPS]
        return self.result(
            ctx, farm["state_version"], status, findings, ev, missing_information=missing,
            proposed_actions=actions,
            constraints={"forbid_chemical_without_diagnosis": True, "require_inspection": True},
            data={"hypotheses": [h["hypothesis"] for h in hyps[:3]], "uncertainty": uncertainty,
                  "observation_ids": obs_ids, "tokens_used": len(tokens)},
            input_fingerprint=self.input_fingerprint(FarmState(**farm), {"observation_ids": obs_ids}),
            mode=mode)
