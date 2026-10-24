from migrate_orders import migrate_orders
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from approval_store import create_refund_proposal
from staff_decisions import decide_proposal


class StaffDecisionTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.db_path = Path(directory.name) / "test.sqlite3"
        migrate_orders(self.db_path, backup=False)

        result = create_refund_proposal(
            "RD-1002", "CUST-001", db_path=self.db_path
        )
        self.proposal_id = result["proposal"]["proposal_id"]

    def decide(self, decision, reason="Reviewed the demo request."):
        return decide_proposal(
            self.proposal_id,
            decision,
            "DEMO-STAFF-001",
            reason,
            db_path=self.db_path,
        )

    def read_status(self):
        with closing(sqlite3.connect(self.db_path)) as connection:
            return connection.execute(
                "SELECT status FROM refund_proposals WHERE proposal_id = ?",
                (self.proposal_id,),
            ).fetchone()[0]

    def test_approval_saves_status_and_reviewer_record(self):
        result = self.decide("approved")

        self.assertTrue(result["ok"])
        self.assertFalse(result["refund_executed"])
        self.assertEqual(self.read_status(), "approved")

        with closing(sqlite3.connect(self.db_path)) as connection:
            record = connection.execute(
                """
                SELECT decision, reviewer_id, reason
                FROM proposal_decisions WHERE proposal_id = ?
                """,
                (self.proposal_id,),
            ).fetchone()

        self.assertEqual(
            record,
            ("approved", "DEMO-STAFF-001", "Reviewed the demo request."),
        )

    def test_rejection_saves_rejected_status(self):
        result = self.decide("rejected")

        self.assertTrue(result["ok"])
        self.assertEqual(self.read_status(), "rejected")
        self.assertFalse(result["refund_executed"])

    def test_second_decision_cannot_overwrite_first(self):
        self.decide("approved")
        result = self.decide("rejected")

        self.assertFalse(result["ok"])
        self.assertEqual(result["error"], "already_decided")
        self.assertEqual(self.read_status(), "approved")

    def test_blank_reason_leaves_request_pending(self):
        with self.assertRaises(ValueError):
            self.decide("approved", reason=" ")

        self.assertEqual(self.read_status(), "pending_approval")

    def test_changed_assessment_blocks_approval(self):
        with patch(
            "staff_decisions.assess_refund",
            return_value={"decision": "staff_review"},
        ):
            result = self.decide("approved")

        self.assertEqual(result["error"], "assessment_changed")
        self.assertEqual(self.read_status(), "pending_approval")


if __name__ == "__main__":
    unittest.main()