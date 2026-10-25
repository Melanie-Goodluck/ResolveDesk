import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

from approval_store import create_refund_proposal
from migrate_orders import migrate_orders
from order_tools import get_order
from refund_execution import execute_simulated_refund
from refund_rules import assess_refund
from staff_decisions import decide_proposal


class RefundExecutionTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.db = Path(directory.name) / 'test.sqlite3'
        migrate_orders(self.db, backup=False)
        self.proposal = create_refund_proposal('RD-1002', 'CUST-001', self.db)['proposal']['proposal_id']

    def approve(self, proposal=None):
        return decide_proposal(proposal or self.proposal, 'approved', 'demo-staff', 'Reviewed', self.db)

    def execute(self, proposal=None):
        return execute_simulated_refund(proposal or self.proposal, 'demo-staff', self.db)

    def sql(self, statement, args=()):
        with closing(sqlite3.connect(self.db)) as conn:
            rows = conn.execute(statement, args).fetchall()
            conn.commit()
            return rows

    def test_approved_execution_updates_order_and_records_history(self):
        self.approve()
        result = self.execute()
        self.assertTrue(result['executed_now'])
        self.assertTrue(result['simulated'])
        self.assertEqual(result['execution']['amount_pence'], 4200)
        self.assertEqual(result['execution']['status'], 'simulated_completed')
        order = get_order('RD-1002', 'CUST-001', self.db)['order']
        self.assertEqual(order['order_status'], 'cancelled')
        self.assertEqual(order['refunded_pence'], 4200)
        self.assertIsNone(order['estimated_delivery_date'])
        self.assertEqual(self.sql('SELECT status FROM refund_proposals'), [('approved',)])
        self.assertEqual(assess_refund('RD-1002', 'CUST-001', self.db)['decision'], 'already_refunded')

    def test_pending_request_cannot_execute(self):
        self.assertEqual(self.execute()['error'], 'not_approved')
        self.assertEqual(self.sql("SELECT refunded_pence FROM orders WHERE order_id='RD-1002'"), [(0,)])

    def test_rejected_request_cannot_execute(self):
        decide_proposal(self.proposal, 'rejected', 'staff', 'Declined', self.db)
        self.assertEqual(self.execute()['error'], 'not_approved')

    def test_unknown_request_returns_not_found(self):
        self.assertEqual(self.execute('missing')['error'], 'proposal_not_found')

    def test_status_without_approval_record_is_insufficient(self):
        self.sql("UPDATE refund_proposals SET status='approved'")
        self.assertEqual(self.execute()['error'], 'approval_record_missing')

    def test_retry_returns_same_execution(self):
        self.approve()
        first, second = self.execute(), self.execute()
        self.assertTrue(first['executed_now'])
        self.assertFalse(second['executed_now'])
        self.assertEqual(first['execution'], second['execution'])
        self.assertEqual(self.sql('SELECT COUNT(*) FROM refund_executions'), [(1,)])

    def test_second_approved_proposal_cannot_refund_same_order(self):
        self.approve()
        other = create_refund_proposal('RD-1002', 'CUST-001', self.db)['proposal']['proposal_id']
        self.approve(other)
        self.execute()
        self.assertEqual(self.execute(other)['error'], 'order_already_executed')
        self.assertEqual(self.sql('SELECT COUNT(*) FROM refund_executions'), [(1,)])

    def test_changed_amount_blocks_execution(self):
        self.approve()
        self.sql("UPDATE orders SET total_pence=4500 WHERE order_id='RD-1002'")
        self.assertEqual(self.execute()['error'], 'assessment_changed')
        self.assertEqual(self.sql("SELECT refunded_pence FROM orders WHERE order_id='RD-1002'"), [(0,)])

    def test_shipped_order_blocks_execution(self):
        self.approve()
        self.sql("UPDATE orders SET order_status='shipped' WHERE order_id='RD-1002'")
        self.assertEqual(self.execute()['error'], 'assessment_changed')

    def test_insert_failure_rolls_back_order_change(self):
        self.approve()
        # Create the ledger with one execution, then reset ONLY this isolated
        # test fixture so we can force an insertion failure after order update.
        self.execute()
        self.sql('DELETE FROM refund_executions')
        self.sql("UPDATE orders SET order_status='processing', refunded_pence=0 WHERE order_id='RD-1002'")
        self.sql("CREATE TRIGGER reject_execution BEFORE INSERT ON refund_executions BEGIN SELECT RAISE(ABORT, 'injected failure'); END")
        before = self.sql("SELECT * FROM orders WHERE order_id='RD-1002'")
        with self.assertRaises(sqlite3.IntegrityError):
            self.execute()
        self.assertEqual(self.sql("SELECT * FROM orders WHERE order_id='RD-1002'"), before)
        self.assertEqual(self.sql('SELECT COUNT(*) FROM refund_executions'), [(0,)])

    def test_concurrent_requests_execute_once(self):
        self.approve()
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: self.execute(), range(2)))
        self.assertEqual(sorted(r['executed_now'] for r in results), [False, True])
        self.assertEqual(self.sql('SELECT COUNT(*) FROM refund_executions'), [(1,)])

    def test_seed_import_cannot_undo_execution(self):
        self.approve()
        self.execute()
        migrate_orders(self.db, backup=False)
        self.assertEqual(assess_refund('RD-1002', 'CUST-001', self.db)['decision'], 'already_refunded')
        self.assertFalse(self.execute()['executed_now'])
