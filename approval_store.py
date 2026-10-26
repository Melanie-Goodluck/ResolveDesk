import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from refund_rules import assess_refund
from database import DEFAULT_DB_PATH, connect_existing




def create_refund_proposal(
    order_id: str,
    customer_id: str,
    db_path: Path = None,
    *, expected_terms: dict | None = None,
) -> dict:
    """Save an eligible proposal without executing a refund."""
    connection = connect_existing(db_path)

    try:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS refund_proposals (
                proposal_id TEXT PRIMARY KEY,
                order_id TEXT NOT NULL,
                customer_id TEXT NOT NULL,
                amount_pence INTEGER NOT NULL CHECK (amount_pence > 0),
                currency TEXT NOT NULL,
                policy_version TEXT NOT NULL,
                status TEXT NOT NULL CHECK (
                    status IN ('pending_approval', 'approved', 'rejected')
                ),
                created_at TEXT NOT NULL,
                assessment_json TEXT NOT NULL
            )
        """)

        connection.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS one_pending_refund
            ON refund_proposals(customer_id, order_id)
            WHERE status = 'pending_approval'
        """)
        connection.commit()

        # Keep the duplicate check and insertion in one transaction.
        connection.execute("BEGIN IMMEDIATE")

        assessment = assess_refund(order_id, customer_id, connection=connection)
        if assessment["decision"] != "eligible_for_proposal":
            connection.rollback()
            return {
                "created": False,
                "reason": "not_eligible_for_proposal",
                "assessment": assessment,
            }
        if expected_terms is not None and any(
            assessment.get(key) != value for key, value in expected_terms.items()
        ):
            connection.rollback()
            return {"created": False, "reason": "assessment_changed", "assessment": assessment}
        customer_id = customer_id.strip()
        order_id = assessment["order_id"]

        existing = connection.execute(
            """
            SELECT * FROM refund_proposals
            WHERE customer_id = ? AND order_id = ?
              AND status = 'pending_approval'
            """,
            (customer_id, order_id),
        ).fetchone()

        if existing is not None:
            connection.commit()
            return {
                "created": False,
                "reason": "existing_pending_proposal",
                "proposal": dict(existing),
            }

        proposal_id = str(uuid4())
        created_at = datetime.now(timezone.utc).isoformat()

        connection.execute(
            """
            INSERT INTO refund_proposals (
                proposal_id, order_id, customer_id, amount_pence,
                currency, policy_version, status, created_at,
                assessment_json
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                proposal_id,
                order_id,
                customer_id,
                assessment["proposed_amount_pence"],
                assessment["currency"],
                assessment["policy_version"],
                "pending_approval",
                created_at,
                json.dumps(assessment),
            ),
        )

        saved = connection.execute(
            "SELECT * FROM refund_proposals WHERE proposal_id = ?",
            (proposal_id,),
        ).fetchone()

        connection.commit()
        return {
            "created": True,
            "reason": "proposal_created",
            "proposal": dict(saved),
        }

    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()
