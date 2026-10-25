import hashlib
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from approval_store import create_refund_proposal
from migrate_orders import migrate_orders
from staff_decisions import decide_proposal
from refund_execution import execute_simulated_refund
from workflow_history import get_workflow_history


class WorkflowHistoryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db = Path(self.temp.name) / 'test.sqlite3'
        migrate_orders(db_path=self.db, backup=False)
        self.pid = create_refund_proposal('RD-1002', 'CUST-001', self.db)['proposal']['proposal_id']

    def decide(self, value='approved'):
        return decide_proposal(self.pid, value, 'DEMO-STAFF-001', 'Demo review.', self.db)

    def history(self):
        return get_workflow_history(self.pid, self.db)

    def test_pending_history_does_not_invent_decision_or_execution(self):
        result = self.history()
        self.assertEqual(result['stage'], 'pending_approval')
        self.assertIsNone(result['decision'])
        self.assertIsNone(result['execution'])

    def test_approval_is_distinct_from_execution(self):
        self.decide()
        result = self.history()
        self.assertEqual(result['stage'], 'approved_not_executed')
        self.assertEqual(result['decision']['reason'], 'Demo review.')
        self.assertIsNone(result['execution'])

    def test_rejected_history(self):
        self.decide('rejected')
        self.assertEqual(self.history()['stage'], 'rejected')

    def test_completed_history_retains_decision_and_exact_execution(self):
        self.decide()
        execution = execute_simulated_refund(self.pid, 'DEMO-STAFF-001', self.db)
        result = self.history()
        self.assertEqual(result['stage'], 'simulated_completed')
        self.assertEqual(result['proposal']['status'], 'approved')
        self.assertEqual(result['execution'], execution['execution'])
        self.assertEqual(result['consistency_issues'], [])

    def test_unknown_id_returns_no_other_customer_data(self):
        self.assertEqual(get_workflow_history("' OR 1=1 --", self.db),
                         {'ok': False, 'error': 'proposal_not_found'})

    def test_missing_database_is_not_created(self):
        missing = Path(self.temp.name) / 'missing.sqlite3'
        with self.assertRaises(RuntimeError):
            get_workflow_history(self.pid, missing)
        self.assertFalse(missing.exists())

    def test_read_does_not_change_database_bytes_or_create_tables(self):
        before = hashlib.sha256(self.db.read_bytes()).hexdigest()
        self.history()
        self.assertEqual(hashlib.sha256(self.db.read_bytes()).hexdigest(), before)
        with closing(sqlite3.connect(self.db)) as conn:
            names = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        self.assertNotIn('refund_executions', names)
        self.assertNotIn('proposal_decisions', names)

    def test_missing_decision_evidence_is_flagged(self):
        with closing(sqlite3.connect(self.db)) as conn:
            conn.execute("UPDATE refund_proposals SET status='approved' WHERE proposal_id=?", (self.pid,))
            conn.commit()
        result = self.history()
        self.assertEqual(result['stage'], 'needs_investigation')
        self.assertTrue(result['consistency_issues'])

    def test_mismatched_execution_is_flagged(self):
        self.decide()
        execute_simulated_refund(self.pid, 'DEMO-STAFF-001', self.db)
        with closing(sqlite3.connect(self.db)) as conn:
            conn.execute('UPDATE refund_executions SET amount_pence=1')
            conn.commit()
        self.assertEqual(self.history()['stage'], 'needs_investigation')


if __name__ == '__main__':
    unittest.main()
