"""Shared agent plumbing: every tool call goes through the gateway with a server-bound context."""
from __future__ import annotations

import hashlib
import json
from typing import Any

from backend.assas import gateway
from backend.assas.gateway import ToolContext
from backend.memory import db
from backend.schemas.models import Finding, ProposedAction, SpecialistResult


def fingerprint(obj: Any) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, default=str).encode()).hexdigest()[:16]


class Agent:
    name: str = ""

    @property
    def actor(self) -> str:
        return f"agent:{self.name}"

    def ctx(self, farm_id: str, run_id: str) -> ToolContext:
        return ToolContext(actor=self.actor, farm_id=farm_id, run_id=run_id)

    def tool(self, ctx: ToolContext, name: str, args: dict | None = None) -> Any:
        return gateway.call(ctx, name, args)

    def result(self, ctx: ToolContext, state_version: int, status: str, findings: list[Finding],
               evidence_ids: list[str], **kw) -> SpecialistResult:
        return SpecialistResult(result_id=db.new_id(f"res-{self.name}"), run_id=ctx.run_id, farm_id=ctx.farm_id,
                                agent=self.name, state_version=state_version, status=status, findings=findings,
                                evidence_ids=sorted(set(evidence_ids)), **kw)


__all__ = ["Agent", "Finding", "ProposedAction", "fingerprint"]
