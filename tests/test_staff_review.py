from migrate_orders import migrate_orders
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from approval_store import create_refund_proposal
from staff_review import list_pending_proposals


class StaffReviewTests(unittest.TestCase):
    def setUp(self):
        self.temp_directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_directory.cleanup)
        self.db_path = Path(self.temp_directory.name) / "test.sqlite3"
        migrate_orders(self.db_path, backup=False)

    def test_missing_database_returns_empty_without_creating_file(self):
        missing = self.db_path.parent / "missing.sqlite3"
        result = list_pending_proposals(missing)

        self.assertEqual(result, [])
        self.assertFalse(missing.exists())

    def test_pending_proposal_is_visible(self):
        created = create_refund_proposal(
            "RD-1002", "CUST-001", db_path=self.db_path
        )

        proposals = list_pending_proposals(self.db_path)

        self.assertEqual(len(proposals), 1)
        self.assertEqual(
            proposals[0]["proposal_id"],
            created["proposal"]["proposal_id"],
        )
        self.assertEqual(proposals[0]["amount_pence"], 4200)
        self.assertEqual(proposals[0]["status"], "pending_approval")

    def test_rejected_proposal_is_not_in_pending_list(self):
        created = create_refund_proposal(
            "RD-1002", "CUST-001", db_path=self.db_path
        )

        # Set up a rejected record only in this temporary test database.
        with closing(sqlite3.connect(self.db_path)) as connection:
            connection.execute(
                """
                UPDATE refund_proposals
                SET status = 'rejected'
                WHERE proposal_id = ?
                """,
                (created["proposal"]["proposal_id"],),
            )
            connection.commit()

        self.assertEqual(list_pending_proposals(self.db_path), [])


if __name__ == "__main__":
    unittest.main()