"""Read-only data for authenticated staff routes; no model calls."""
from contextlib import closing
from database import connect_existing
from workflow_history import get_workflow_history
from order_tools import get_order
from refund_rules import assess_refund


def pending_page(limit=20, offset=0, db_path=None, status="pending_approval"):
    if status not in ("pending_approval", "approved"):
        raise ValueError("Unsupported queue status.")
    with closing(connect_existing(db_path, readonly=True)) as conn:
        conn.execute('BEGIN')
        if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='refund_proposals'").fetchone():
            return {'proposals': [], 'total': 0, 'has_more': False}
        total=conn.execute("SELECT COUNT(*) FROM refund_proposals WHERE status=?", (status,)).fetchone()[0]
        rows=conn.execute("""SELECT proposal_id,order_id,customer_id,amount_pence,currency,policy_version,status,created_at
            FROM refund_proposals WHERE status=?
            ORDER BY created_at,proposal_id LIMIT ? OFFSET ?""",(status,limit,offset)).fetchall()
        return {'proposals':[dict(r) for r in rows], 'total':total, 'has_more':offset+len(rows)<total}


def review_detail(proposal_id, db_path=None):
    history=get_workflow_history(proposal_id,db_path)
    if not history['ok']:return history
    proposal=history['proposal']
    proposal.pop('assessment_json',None)
    lookup=get_order(proposal['order_id'],proposal['customer_id'],db_path)
    assessment=assess_refund(proposal['order_id'],proposal['customer_id'],db_path)
    return {**history,'order':lookup.get('order'), 'assessment':assessment}
