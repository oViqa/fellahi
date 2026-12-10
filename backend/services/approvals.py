"""Exact-version farmer approval -> in-app tasks, in one transaction, idempotent."""
from __future__ import annotations

from datetime import datetime, timezone

from backend.assas import gateway
from backend.memory import db
from backend.schemas.models import ApprovalIn


class ApprovalError(Exception):
    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status, self.detail = status, detail


def _record(user: dict, plan: dict | None, decision: str, reason: str, body: ApprovalIn, protected=False) -> None:
    ctx = gateway.ToolContext(actor=f"user:{user['user_id']}", farm_id=plan["farm_id"] if plan else "?",
                              run_id=plan["run_id"] if plan else "?")
    gateway.record(ctx, "plan.approve", decision, reason,
                   {"plan_id": plan["plan_id"] if plan else None, "state_version": body.state_version}, protected)


def approve(plan_id: str, user: dict, body: ApprovalIn) -> dict:
    plan = db.row("SELECT * FROM plans WHERE plan_id=?", (plan_id,))
    if not plan:
        raise ApprovalError(404, "unknown plan")

    def deny(status: int, reason: str):
        _record(user, plan, "deny", reason, body)
        raise ApprovalError(status, reason)

    if user["role"] != "farmer" or plan["farm_id"] not in user["farms"]:
        deny(403, "wrong owner: approver is not the farmer for this farm (scope)")

    with db.tx() as conn:
        existing = conn.execute("SELECT * FROM approvals WHERE plan_id=?", (plan_id,)).fetchone()
        reason = None
        if existing:
            cur_status = conn.execute("SELECT status FROM plans WHERE plan_id=?", (plan_id,)).fetchone()[0]
            if cur_status != "approved":
                result, reason = None, f"stale plan: status is '{cur_status}' (earlier approval no longer valid)"
            elif existing["content_hash"] == body.content_hash and existing["approver_id"] == user["user_id"]:
                tasks = [dict(r) for r in conn.execute("SELECT * FROM tasks WHERE plan_id=? ORDER BY seq", (plan_id,))]
                result = {"replayed": True, "approval_id": existing["approval_id"], "plan_id": plan_id, "tasks": tasks}
            else:
                result = None
        else:
            result = None
            farm_v = conn.execute("SELECT state_version FROM farms WHERE farm_id=?", (plan["farm_id"],)).fetchone()[0]
            reason = None
            if plan["status"] != "proposed":
                reason = f"stale plan: status is '{plan['status']}'"
            elif body.content_hash != plan["content_hash"]:
                reason = "content hash does not match the proposed plan version"
            elif body.state_version != plan["state_version"] or plan["state_version"] != farm_v:
                reason = f"stale state version: plan v{plan['state_version']}, request v{body.state_version}, farm v{farm_v}"
            elif datetime.fromisoformat(plan["expires_at"]) < datetime.now(timezone.utc):
                reason = "plan approval window expired"
            if reason is None:
                approval_id = db.new_id("appr")
                conn.execute("INSERT INTO approvals VALUES (?,?,?,?,?,?,?,?)",
                             (approval_id, plan_id, plan["farm_id"], user["user_id"], body.content_hash,
                              body.state_version, body.idempotency_key, db.now()))
                conn.execute("UPDATE plans SET status='approved' WHERE plan_id=?", (plan_id,))
                content = db.unj(plan["content_json"])
                for i, a in enumerate(content["selected"]["actions"], 1):
                    conn.execute("INSERT OR IGNORE INTO tasks VALUES (?,?,?,?,?,?,?,?,?)",
                                 (f"task-{plan_id}-{i}", plan["farm_id"], plan_id, i, a["type"], a["title"],
                                  a["title_en"], "open", db.now()))
                tasks = [dict(r) for r in conn.execute("SELECT * FROM tasks WHERE plan_id=? ORDER BY seq", (plan_id,))]
                result = {"replayed": False, "approval_id": approval_id, "plan_id": plan_id, "tasks": tasks}
    if result is None:
        deny(409, reason or "plan already approved with different content or by a different approver")
    _record(user, plan, "allow", "exact version, hash, scope and expiry verified" if not result["replayed"]
            else "idempotent replay: existing approval returned, no new tasks", body)
    return result
