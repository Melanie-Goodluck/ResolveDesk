import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from approval_store import DEFAULT_DB_PATH
from refund_rules import assess_refund


def decide_proposal(
    proposal_id: str,
    decision: str,
    reviewer_id: str,
    reason: str,
    db_path: Path = None,
) -> dict:
    """Record a local demo staff decision. Does not execute a refund."""
    if decision not in {"approved", "rejected"}:
        raise ValueError("Decision must be approved or rejected.")

    if not isinstance(reviewer_id, str) or not reviewer_id.strip():
        raise ValueError("A reviewer ID is required.")

    if not isinstance(reason, str) or not reason.strip():
        raise ValueError("A decision reason is required.")

    import database
    db_path = Path(db_path if db_path is not None else database.DEFAULT_DB_PATH).resolve()
    if not db_path.exists():
        return {"ok": False, "error": "proposal_not_found"}

    # Open an existing database; do not silently create a new one.
    connection = sqlite3.connect(
        db_path.as_uri() + "?mode=rw",
        uri=True,
        timeout=10,
    )
    connection.row_factory = sqlite3.Row

    try:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("BEGIN IMMEDIATE")
        if not connection.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='refund_proposals'").fetchone():
            connection.rollback()
            return {"ok": False, "error": "proposal_not_found"}


        connection.execute("""
            CREATE TABLE IF NOT EXISTS proposal_decisions (
                proposal_id TEXT PRIMARY KEY
                    REFERENCES refund_proposals(proposal_id),
                decision TEXT NOT NULL
                    CHECK (decision IN ('approved', 'rejected')),
                reviewer_id TEXT NOT NULL,
                reason TEXT NOT NULL,
                decided_at TEXT NOT NULL
            )
        """)

        proposal = connection.execute(
            "SELECT * FROM refund_proposals WHERE proposal_id = ?",
            (proposal_id,),
        ).fetchone()

        if proposal is None:
            connection.rollback()
            return {"ok": False, "error": "proposal_not_found"}

        if proposal["status"] != "pending_approval":
            connection.rollback()
            return {
                "ok": False,
                "error": "already_decided",
                "status": proposal["status"],
            }

        if decision == "approved":
            # Check current eligibility and compare it with the proposal.
            assessment = assess_refund(
                proposal["order_id"],
                proposal["customer_id"],
                connection=connection,
            )

            unchanged = (
                assessment.get("decision") == "eligible_for_proposal"
                and assessment.get("proposed_amount_pence")
                == proposal["amount_pence"]
                and assessment.get("currency") == proposal["currency"]
                and assessment.get("policy_version")
                == proposal["policy_version"]
            )

            if not unchanged:
                connection.rollback()
                return {
                    "ok": False,
                    "error": "assessment_changed",
                    "message": "The proposal needs a fresh assessment.",
                }

        decided_at = datetime.now(timezone.utc).isoformat()

        connection.execute(
            """
            UPDATE refund_proposals
            SET status = ?
            WHERE proposal_id = ? AND status = 'pending_approval'
            """,
            (decision, proposal_id),
        )

        connection.execute(
            """
            INSERT INTO proposal_decisions (
                proposal_id, decision, reviewer_id, reason, decided_at
            )
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                proposal_id,
                decision,
                reviewer_id.strip(),
                reason.strip(),
                decided_at,
            ),
        )

        connection.commit()

        return {
            "ok": True,
            "proposal_id": proposal_id,
            "status": decision,
            "reviewer_id": reviewer_id.strip(),
            "reason": reason.strip(),
            "decided_at": decided_at,
            "refund_executed": False,
        }

    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()
