"""Read-only, local staff history. Demo labels are not authentication."""
import argparse
import json
import sqlite3
from contextlib import closing

from database import connect_existing


def get_workflow_history(proposal_id: str, db_path=None) -> dict:
    """Read saved evidence in one consistent snapshot; never create tables."""
    if not isinstance(proposal_id, str) or not proposal_id.strip():
        raise ValueError('A proposal ID is required.')
    proposal_id = proposal_id.strip()
    with closing(connect_existing(db_path, readonly=True)) as connection:
        # All reads see the same snapshot even if another process writes later.
        connection.execute('BEGIN')
        tables = {r[0] for r in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        if 'refund_proposals' not in tables:
            return {'ok': False, 'error': 'proposal_not_found'}
        row = connection.execute(
            'SELECT * FROM refund_proposals WHERE proposal_id = ?',
            (proposal_id,)).fetchone()
        if row is None:
            return {'ok': False, 'error': 'proposal_not_found'}
        proposal = dict(row)
        decision = execution = None
        if 'proposal_decisions' in tables:
            row = connection.execute(
                'SELECT * FROM proposal_decisions WHERE proposal_id = ?',
                (proposal_id,)).fetchone()
            decision = dict(row) if row else None
        if 'refund_executions' in tables:
            row = connection.execute(
                'SELECT * FROM refund_executions WHERE proposal_id = ?',
                (proposal_id,)).fetchone()
            execution = dict(row) if row else None

        issues = []
        if proposal['status'] in ('approved', 'rejected') and decision is None:
            issues.append('Proposal has a decision status but no decision record.')
        if decision and decision['decision'] != proposal['status']:
            issues.append('Proposal status and saved decision disagree.')
        if execution and (not decision or decision['decision'] != 'approved'):
            issues.append('Execution has no matching recorded approval.')
        if execution and any(execution[k] != proposal[k] for k in (
                'order_id', 'customer_id', 'amount_pence', 'currency', 'policy_version')):
            issues.append('Execution details do not match the proposal.')

        if issues:
            stage = 'needs_investigation'
        elif execution:
            stage = 'simulated_completed'
        elif decision:
            stage = 'approved_not_executed' if decision['decision'] == 'approved' else 'rejected'
        else:
            stage = 'pending_approval'
        return {'ok': True, 'stage': stage, 'proposal': proposal,
                'decision': decision, 'execution': execution,
                'consistency_issues': issues}


def main():
    parser = argparse.ArgumentParser(description='Read local demo workflow history.')
    parser.add_argument('proposal_id')
    args = parser.parse_args()
    print('ResolveDesk — local workflow history')
    print('Read-only view. No decisions, cancellations or refunds are performed.')
    print('Staff IDs are demo labels, not verified identities.\n')
    try:
        result = get_workflow_history(args.proposal_id)
    except (sqlite3.Error, RuntimeError, ValueError) as exc:
        parser.exit(1, f'Could not read history: {exc}\n')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
