"""Read-only, customer-scoped refund tracking with an explicit public projection."""
from contextlib import closing
from database import connect_existing


def list_customer_requests(customer_id, limit=20, offset=0, db_path=None, *, order_id=None):
    if not isinstance(customer_id, str) or not customer_id.strip():
        raise ValueError('Customer identity is required.')
    if type(limit) is not int or not 1 <= limit <= 100 or type(offset) is not int or offset < 0:
        raise ValueError('Invalid pagination.')
    with closing(connect_existing(db_path, readonly=True)) as conn:
        conn.execute('BEGIN')
        tables={r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if 'refund_proposals' not in tables:
            return {'requests':[], 'total':0, 'has_more':False}
        scope='FROM refund_proposals p JOIN orders o ON o.order_id=p.order_id AND o.customer_id=p.customer_id WHERE p.customer_id=?'
        params = (customer_id,)
        if order_id is not None:
            scope += ' AND p.order_id=?'
            params += (order_id,)
        total=conn.execute('SELECT COUNT(*) '+scope,params).fetchone()[0]
        proposals=conn.execute('SELECT p.* '+scope+' ORDER BY p.created_at DESC,p.proposal_id DESC LIMIT ? OFFSET ?', params+(limit,offset)).fetchall()
        requests=[]
        for p in proposals:
            d=conn.execute('SELECT * FROM proposal_decisions WHERE proposal_id=?',(p['proposal_id'],)).fetchone() if 'proposal_decisions' in tables else None
            e=conn.execute('SELECT * FROM refund_executions WHERE proposal_id=?',(p['proposal_id'],)).fetchone() if 'refund_executions' in tables else None
            consistent=(p['status'] in ('pending_approval','approved','rejected')
                and ((p['status']=='pending_approval' and d is None) or (d is not None and d['decision']==p['status'] and p['status'] in ('approved','rejected'))))
            if e:
                consistent=consistent and p['status']=='approved' and e['status']=='simulated_completed' and all(e[k]==p[k] for k in ('order_id','customer_id','amount_pence','currency','policy_version'))
            stage=('status_unavailable' if not consistent else 'simulated_completed' if e else 'approved_not_executed' if p['status']=='approved' else p['status'])
            requests.append({
                'proposal_id':p['proposal_id'], 'order_id':p['order_id'],
                'amount_pence':p['amount_pence'], 'currency':p['currency'],
                'status':stage, 'created_at':p['created_at'],
                'decided_at':d['decided_at'] if consistent and d else None,
                'executed_at':e['executed_at'] if consistent and e else None,
                'simulated':True,
            })
        return {'requests':requests,'total':total,'has_more':offset+len(requests)<total}
