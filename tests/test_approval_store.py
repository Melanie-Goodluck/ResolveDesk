from migrate_orders import migrate_orders
import sqlite3
import tempfile
import unittest
from pathlib import Path

from contextlib import closing

from approval_store import create_refund_proposal


class ApprovalStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp_directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_directory.cleanup)
        self.db_path = Path(self.temp_directory.name) / "test.sqlite3"
        migrate_orders(self.db_path, backup=False)

    def create_proposal(self, order_id, customer_id="CUST-001"):
        return create_refund_proposal(
            order_id,
            customer_id,
            db_path=self.db_path,
        )

    def test_eligible_order_creates_pending_proposal(self):
        result = self.create_proposal("RD-1002")

        self.assertTrue(result["created"])
        proposal = result["proposal"]

        self.assertEqual(proposal["status"], "pending_approval")
        self.assertEqual(proposal["amount_pence"], 4200)
        self.assertEqual(proposal["currency"], "GBP")
        self.assertEqual(proposal["customer_id"], "CUST-001")
        self.assertEqual(proposal["policy_version"], "demo-v1")

    def test_proposal_is_saved_in_database(self):
        result = self.create_proposal("RD-1002")
        proposal_id = result["proposal"]["proposal_id"]

        # Open a separate connection to verify the saved record.
        with closing(sqlite3.connect(self.db_path)) as connection:
            saved = connection.execute(
                """
                SELECT order_id, amount_pence, status
                FROM refund_proposals
                WHERE proposal_id = ?
                """,
                (proposal_id,),
            ).fetchone()

        self.assertEqual(saved, ("RD-1002", 4200, "pending_approval"))

    def test_repeated_request_returns_same_pending_proposal(self):
        first = self.create_proposal("RD-1002")
        second = self.create_proposal("RD-1002")

        self.assertFalse(second["created"])
        self.assertEqual(second["reason"], "existing_pending_proposal")
        self.assertEqual(
            first["proposal"]["proposal_id"],
            second["proposal"]["proposal_id"],
        )

        with closing(sqlite3.connect(self.db_path)) as connection:
            count = connection.execute(
                "SELECT COUNT(*) FROM refund_proposals"
            ).fetchone()[0]

        self.assertEqual(count, 1)

    def test_ineligible_requests_create_no_extra_records(self):
        # Establish the database with one eligible proposal.
        self.create_proposal("RD-1002")

        cases = [
            ("RD-1001", "staff_review"),
            ("RD-1004", "already_refunded"),
            ("RD-1003", "order_unavailable"),
            ("RD-9999", "order_unavailable"),
        ]

        for order_id, expected_decision in cases:
            with self.subTest(order_id=order_id):
                result = self.create_proposal(order_id)

                self.assertFalse(result["created"])
                self.assertEqual(
                    result["reason"], "not_eligible_for_proposal"
                )
                self.assertEqual(
                    result["assessment"]["decision"],
                    expected_decision,
                )
                self.assertNotIn("proposal", result)

        with closing(sqlite3.connect(self.db_path)) as connection:
            count = connection.execute(
                "SELECT COUNT(*) FROM refund_proposals"
            ).fetchone()[0]

        self.assertEqual(count, 1)


if __name__ == "__main__":
    unittest.main()