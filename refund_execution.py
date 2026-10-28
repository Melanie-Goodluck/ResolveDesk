"""Local simulation only. No payment provider or real refund is involved."""
import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from uuid import uuid4

from database import connect_existing
from refund_rules import assess_refund


def execute_simulated_refund(proposal_id: str, executor_id: str, db_path=None, *, expected_terms=None) -> dict:
    """Execute an approved full refund once in the local demo database.

    CLI executor_id is a demo audit label. Authenticated staff routes must supply
    the session user ID. Never expose this function as an agent tool.
    """
    if not isinstance(proposal_id, str) or not proposal_id.strip():
        raise ValueError('A proposal ID is required.')
    if not isinstance(executor_id, str) or not executor_id.strip():
        raise ValueError('An executor ID is required.')
    proposal_id, executor_id = proposal_id.strip(), executor_id.strip()

    with closing(connect_existing(db_path)) as conn:
        try:
            conn.execute('BEGIN IMMEDIATE')
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if 'refund_proposals' not in tables:
                conn.rollback()
                return {'ok': False, 'error': 'proposal_not_found'}
            proposal = conn.execute('SELECT * FROM refund_proposals WHERE proposal_id = ?', (proposal_id,)).fetchone()
            if proposal is None:
                conn.rollback()
                return {'ok': False, 'error': 'proposal_not_found'}
            if expected_terms is not None and any(
                expected_terms.get(k) != proposal[k]
                for k in ('order_id', 'amount_pence', 'currency', 'policy_version')
            ):
                conn.rollback()
                return {'ok': False, 'error': 'terms_changed'}
            if proposal['status'] != 'approved':
                conn.rollback()
                return {'ok': False, 'error': 'not_approved'}
            decision = None
            if 'proposal_decisions' in tables:
                decision = conn.execute('SELECT * FROM proposal_decisions WHERE proposal_id = ?', (proposal_id,)).fetchone()
            if decision is None or decision['decision'] != 'approved':
                conn.rollback()
                return {'ok': False, 'error': 'approval_record_missing'}

            conn.execute('''CREATE TABLE IF NOT EXISTS refund_executions (
                execution_id TEXT PRIMARY KEY,
                proposal_id TEXT NOT NULL UNIQUE REFERENCES refund_proposals(proposal_id),
                order_id TEXT NOT NULL UNIQUE REFERENCES orders(order_id),
                customer_id TEXT NOT NULL,
                amount_pence INTEGER NOT NULL CHECK(amount_pence > 0),
                currency TEXT NOT NULL,
                policy_version TEXT NOT NULL,
                executor_id TEXT NOT NULL,
                executed_at TEXT NOT NULL,
                status TEXT NOT NULL CHECK(status = 'simulated_completed')
            )''')
            existing = conn.execute('SELECT * FROM refund_executions WHERE proposal_id = ?', (proposal_id,)).fetchone()
            if existing:
                conn.commit()
                return {'ok': True, 'executed_now': False, 'simulated': True,
                        'reason': 'already_executed', 'execution': dict(existing)}
            other = conn.execute('SELECT execution_id FROM refund_executions WHERE order_id = ?', (proposal['order_id'],)).fetchone()
            if other:
                conn.rollback()
                return {'ok': False, 'error': 'order_already_executed'}

            assessment = assess_refund(proposal['order_id'], proposal['customer_id'], connection=conn)
            if not (
                assessment.get('decision') == 'eligible_for_proposal'
                and assessment.get('proposed_amount_pence') == proposal['amount_pence']
                and assessment.get('currency') == proposal['currency']
                and assessment.get('policy_version') == proposal['policy_version']
            ):
                conn.rollback()
                return {'ok': False, 'error': 'assessment_changed'}

            execution_id = str(uuid4())
            timestamp = datetime.now(timezone.utc).isoformat()
            updated = conn.execute('''UPDATE orders SET
                order_status = 'cancelled', delivery_status = 'not_dispatched',
                delivery_note = 'Cancelled before dispatch by the local refund simulation.',
                estimated_delivery_date = NULL, refunded_pence = total_pence
                WHERE order_id = ? AND customer_id = ? AND refunded_pence = 0
                  AND order_status = 'processing' AND delivery_status = 'not_dispatched'
                  AND total_pence = ? AND currency = ?''',
                (proposal['order_id'], proposal['customer_id'], proposal['amount_pence'], proposal['currency']))
            if updated.rowcount != 1:
                raise RuntimeError('Order changed unexpectedly; execution rolled back.')

            conn.execute('''INSERT INTO refund_executions (
                execution_id, proposal_id, order_id, customer_id, amount_pence,
                currency, policy_version, executor_id, executed_at, status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)''', (
                execution_id, proposal_id, proposal['order_id'], proposal['customer_id'],
                proposal['amount_pence'], proposal['currency'], proposal['policy_version'],
                executor_id, timestamp, 'simulated_completed'))
            saved = dict(conn.execute('SELECT * FROM refund_executions WHERE execution_id = ?', (execution_id,)).fetchone())
            conn.commit()
            return {'ok': True, 'executed_now': True, 'simulated': True,
                    'reason': 'simulated_refund_recorded', 'execution': saved}
        except Exception:
            conn.rollback()
            raise


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description='Record a local simulated refund; no real money moves.')
    parser.add_argument('proposal_id')
    args = parser.parse_args()
    print('Local demonstration only: this changes the demo order and records a simulated refund.')
    if input('Type yes to execute this approved demo request: ').strip().lower() != 'yes':
        print('No execution requested.')
    else:
        try:
            print(json.dumps(execute_simulated_refund(args.proposal_id, 'DEMO-STAFF-001'), indent=2))
        except (sqlite3.Error, RuntimeError, ValueError) as exc:
            parser.exit(1, f'Execution failed: {exc}\n')
