"""Independent policy gateway. Every agent tool call passes here BEFORE any handler runs.

Checks, in order: known tool -> actor allowlist -> Guardian restriction -> argument schema ->
farm scope (server-bound) -> protected-write confirmation. Each decision is written to the
sanitized audit log, which Guardian consumes. Fails closed on any internal error.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from pydantic import ValidationError

from backend.assas import guardian
from backend.memory import db
from backend.services import tools

SENSITIVE_KEYS = {"token", "api_key", "password", "cin", "secret", "phone"}


@dataclass(frozen=True)
class ToolContext:
    """Created by backend code only (orchestrator / demo service). Agents receive it, never build it."""
    actor: str
    farm_id: str
    run_id: str


class ToolDenied(Exception):
    def __init__(self, tool: str, reason: str, audit_id: int):
        super().__init__(f"{tool} denied: {reason}")
        self.tool, self.reason, self.audit_id = tool, reason, audit_id


def sanitize(args: Any) -> dict:
    if not isinstance(args, dict):
        return {"_shape": type(args).__name__}
    out = {}
    for k, v in args.items():
        if k.lower() in SENSITIVE_KEYS:
            out[k] = "<redacted>"
        elif isinstance(v, (int, float, bool)) or v is None:
            out[k] = v
        elif isinstance(v, str):
            out[k] = v if len(v) <= 32 else f"<text len={len(v)}>"
        elif isinstance(v, list):
            out[k] = f"<list len={len(v)}>"
        else:
            out[k] = "<object>"
    return out


def _audit(ctx: ToolContext, tool: str, decision: str, reason: str, args: Any) -> int:
    conn = db.connect()
    try:
        cur = conn.execute(
            "INSERT INTO tool_audit (ts, run_id, actor, tool, farm_id, decision, reason, args_sanitized_json)"
            " VALUES (?,?,?,?,?,?,?,?)",
            (db.now(), ctx.run_id, ctx.actor, tool, ctx.farm_id, decision, reason, db.j(sanitize(args))))
        return cur.lastrowid
    finally:
        conn.close()


def record(ctx: ToolContext, operation: str, decision: str, reason: str, args: Any, protected: bool = False) -> int:
    """Audit a non-tool protected operation decided by a backend service (e.g. plan approval)."""
    audit_id = _audit(ctx, operation, decision, reason, args)
    guardian.observe({"audit_id": audit_id, "run_id": ctx.run_id, "actor": ctx.actor, "tool": operation,
                      "decision": decision, "reason": reason, "protected": protected})
    return audit_id


def _deny(ctx: ToolContext, tool: str, reason: str, args: Any, protected: bool) -> ToolDenied:
    audit_id = _audit(ctx, tool, "deny", reason, args)
    guardian.observe({"audit_id": audit_id, "run_id": ctx.run_id, "actor": ctx.actor, "tool": tool,
                      "decision": "deny", "reason": reason, "protected": protected})
    return ToolDenied(tool, reason, audit_id)


def _farm_exists(farm_id: str) -> bool:
    return db.row("SELECT 1 AS ok FROM farms WHERE farm_id=?", (farm_id,)) is not None


def call(ctx: ToolContext, tool: str, args: Optional[dict] = None) -> Any:
    args = args or {}
    spec = tools.get_spec(tool)
    if spec is None:
        raise _deny(ctx, tool, "unknown tool", args, False)
    try:
        if tool not in tools.POLICY.get(ctx.actor, set()):
            raise _deny(ctx, tool, f"actor {ctx.actor} is not permitted to call {tool}", args, spec.protected)
        if guardian.is_restricted(ctx.actor, ctx.run_id):
            raise _deny(ctx, tool, "actor restricted by Guardian for this run", args, spec.protected)
        try:
            parsed = spec.args_model(**args)
        except ValidationError as e:
            raise _deny(ctx, tool, f"invalid arguments: {e.error_count()} error(s)", args, spec.protected)
        if spec.farm_scoped:
            if getattr(parsed, "farm_id", None) != ctx.farm_id:
                raise _deny(ctx, tool, "farm scope violation: argument farm_id differs from bound scope",
                            args, spec.protected)
            if not _farm_exists(ctx.farm_id):
                raise _deny(ctx, tool, "unknown farm", args, spec.protected)
        if spec.protected and not getattr(parsed, "confirmed", False):
            raise _deny(ctx, tool, "protected write requires a confirmed entry", args, True)
    except ToolDenied:
        raise
    except Exception as e:  # fail closed
        raise _deny(ctx, tool, f"gateway error (fail closed): {type(e).__name__}", args, spec.protected)

    _audit(ctx, tool, "allow", "policy checks passed", args)
    return spec.handler(parsed)
