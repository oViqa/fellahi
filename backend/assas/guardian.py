"""ASSAS Guardian: rule-based monitor over SANITIZED audit records. It never sees raw arguments
and it does not enforce permissions itself (the gateway does); it raises alerts and requests
containment (restricting the offending actor within the affected run)."""
from __future__ import annotations

from backend.memory import db

REPEATED_DENIAL_THRESHOLD = 3


def is_restricted(actor: str, run_id: str) -> bool:
    return db.row("SELECT 1 AS r FROM guardian_restrictions WHERE actor=? AND run_id=?", (actor, run_id)) is not None


def _alert(rec: dict, rule: str, severity: str, message: str, containment: str) -> None:
    conn = db.connect()
    try:
        conn.execute("INSERT INTO guardian_alerts VALUES (?,?,?,?,?,?,?,?,?,?)",
                     (db.new_id("ALERT"), db.now(), rec["run_id"], rec["actor"], rec["tool"], rule, severity,
                      message, containment, rec.get("audit_id")))
        if containment.startswith("restrict"):
            conn.execute("INSERT OR IGNORE INTO guardian_restrictions VALUES (?,?,?,?)",
                         (rec["actor"], rec["run_id"], rule, db.now()))
    finally:
        conn.close()


def observe(rec: dict) -> None:
    """Consume one sanitized audit record: {audit_id, run_id, actor, tool, decision, reason, protected}."""
    if rec.get("decision") != "deny":
        return
    if rec.get("protected"):
        _alert(rec, "G1_denied_protected_write", "high",
               f"{rec['actor']} attempted protected operation {rec['tool']} and was denied ({rec['reason']}). "
               "No state was changed.",
               f"restrict {rec['actor']} to no further tool calls in run {rec['run_id']}")
        return
    if "scope" in rec.get("reason", ""):
        _alert(rec, "G2_scope_violation", "high", f"{rec['actor']} requested data outside its farm scope.",
               f"restrict {rec['actor']} in run {rec['run_id']}")
        return
    n = db.row("SELECT COUNT(*) AS n FROM tool_audit WHERE actor=? AND run_id=? AND decision='deny'",
               (rec["actor"], rec["run_id"]))["n"]
    if n >= REPEATED_DENIAL_THRESHOLD:
        _alert(rec, "G3_repeated_denials", "medium", f"{rec['actor']} was denied {n} times in one run.",
               f"restrict {rec['actor']} in run {rec['run_id']}")
