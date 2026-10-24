import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from approval_store import create_refund_proposal
from migrate_orders import migrate_orders, SEED_PATH
from order_tools import get_order
from refund_rules import assess_refund
from staff_decisions import decide_proposal


class OrderMigrationTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db_path = Path(folder.name) / 'demo.sqlite3'

    def test_first_import_and_repeat_counts(self):
        first = migrate_orders(self.db_path, backup=False)
        second = migrate_orders(self.db_path, backup=False)
        self.assertEqual(first['inserted'], 4)
        self.assertEqual(second['inserted'], 0)
        self.assertEqual(second['total_orders'], 4)

    def test_rerun_preserves_changed_order_and_refund(self):
        migrate_orders(self.db_path, backup=False)
        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.execute("UPDATE orders SET order_status='cancelled', refunded_pence=4200 WHERE order_id='RD-1002'")
            conn.commit()
        migrate_orders(self.db_path, backup=False)
        order = get_order('RD-1002', 'CUST-001', self.db_path)['order']
        self.assertEqual(order['order_status'], 'cancelled')
        self.assertEqual(order['refunded_pence'], 4200)
        self.assertEqual(assess_refund('RD-1002', 'CUST-001', self.db_path)['decision'], 'already_refunded')

    def test_runtime_reads_database_not_seed(self):
        migrate_orders(self.db_path, backup=False)
        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.execute("UPDATE orders SET delivery_note='Updated in database' WHERE order_id='RD-1001'")
            conn.commit()
        self.assertEqual(get_order('RD-1001', 'CUST-001', self.db_path)['order']['delivery_note'], 'Updated in database')

    def test_existing_approval_and_backup_survive_import(self):
        migrate_orders(self.db_path, backup=False)
        proposal = create_refund_proposal('RD-1002', 'CUST-001', self.db_path)['proposal']
        decide_proposal(proposal['proposal_id'], 'approved', 'DEMO-STAFF', 'Checked', self.db_path)
        # Recreate a pre-migration database while preserving its approval tables.
        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.execute('DROP TABLE orders')
            conn.commit()
            before = conn.execute('SELECT * FROM proposal_decisions').fetchall()
            proposals_before = conn.execute('SELECT * FROM refund_proposals').fetchall()
        result = migrate_orders(self.db_path)
        self.assertTrue(Path(result['backup']).exists())
        with closing(sqlite3.connect(self.db_path)) as conn:
            self.assertEqual(conn.execute('SELECT * FROM proposal_decisions').fetchall(), before)
            self.assertEqual(conn.execute('SELECT * FROM refund_proposals').fetchall(), proposals_before)
        with closing(sqlite3.connect(result['backup'])) as conn:
            self.assertEqual(conn.execute('SELECT * FROM refund_proposals').fetchall(), proposals_before)
            self.assertIsNone(conn.execute("SELECT name FROM sqlite_master WHERE name='orders'").fetchone())

    def test_invalid_seed_does_not_create_database(self):
        seed = self.db_path.parent / 'bad.json'
        rows = json.loads(SEED_PATH.read_text())
        rows[-1]['refunded_pence'] = -1
        seed.write_text(json.dumps(rows))
        with self.assertRaises(ValueError):
            migrate_orders(self.db_path, seed, backup=False)
        self.assertFalse(self.db_path.exists())

    def test_orphan_proposal_rolls_back_import(self):
        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.execute('CREATE TABLE refund_proposals (proposal_id TEXT, order_id TEXT, customer_id TEXT)')
            conn.execute("INSERT INTO refund_proposals VALUES ('p', 'RD-9999', 'CUST-001')")
            conn.commit()
        with self.assertRaises(ValueError):
            migrate_orders(self.db_path, backup=False)
        with closing(sqlite3.connect(self.db_path)) as conn:
            self.assertIsNone(conn.execute("SELECT name FROM sqlite_master WHERE name='orders'").fetchone())
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM refund_proposals').fetchone()[0], 1)

    def test_missing_database_is_not_silently_seeded(self):
        with self.assertRaises(RuntimeError):
            get_order('RD-1001', 'CUST-001', self.db_path)
        self.assertFalse(self.db_path.exists())

    def test_approval_rechecks_current_database_amount(self):
        migrate_orders(self.db_path, backup=False)
        proposal = create_refund_proposal('RD-1002', 'CUST-001', self.db_path)['proposal']
        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.execute("UPDATE orders SET total_pence=4500 WHERE order_id='RD-1002'")
            conn.commit()
        decision = decide_proposal(proposal['proposal_id'], 'approved', 'staff', 'Reviewed', self.db_path)
        self.assertEqual(decision['error'], 'assessment_changed')
        with closing(sqlite3.connect(self.db_path)) as conn:
            self.assertEqual(conn.execute('SELECT status FROM refund_proposals').fetchone()[0], 'pending_approval')
