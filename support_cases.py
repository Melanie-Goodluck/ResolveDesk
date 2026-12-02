"""Explicit human-assessment handoff. Never changes orders or refund decisions."""
import json
from contextlib import closing
from datetime import datetime, timezone
from uuid import uuid4
from database import connect_existing
from order_tools import get_order
from refund_rules import assess_refund


class CaseError(ValueError):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


def _schema(c):
    c.execute('''CREATE TABLE IF NOT EXISTS support_cases (
        case_id TEXT PRIMARY KEY, order_id TEXT NOT NULL, customer_id TEXT NOT NULL,
        message TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('open','resolved')),
        created_at TEXT NOT NULL, assessment_json TEXT NOT NULL,
        resolved_at TEXT, reviewer_id TEXT, reply TEXT)''')
    c.execute("CREATE UNIQUE INDEX IF NOT EXISTS one_open_support_case ON support_cases(customer_id,order_id) WHERE status='open'")
    c.execute('''CREATE TABLE IF NOT EXISTS support_case_submissions (
        customer_id TEXT NOT NULL, request_id TEXT NOT NULL,
        order_id TEXT NOT NULL, message TEXT NOT NULL,
        case_id TEXT NOT NULL REFERENCES support_cases(case_id),
        PRIMARY KEY(customer_id,request_id))''')


def _public(row, staff=False):
    keys = ['case_id','order_id','message','status','created_at','resolved_at','reply']
    if staff:
        keys += ['customer_id','reviewer_id']
    return {key: row[key] for key in keys}


def create_case(order_id, customer_id, message, request_id, db_path=None):
    if not all(isinstance(v,str) and v.strip() for v in (order_id,customer_id,message,request_id)) or len(message.strip()) > 2000:
        raise CaseError('invalid_request')
    order_id, message = order_id.strip().upper(), message.strip()
    with closing(connect_existing(db_path)) as c:
        try:
            c.execute('BEGIN IMMEDIATE')
            if not get_order(order_id,customer_id,connection=c)['ok']:
                raise CaseError('order_unavailable')
            _schema(c)
            previous = c.execute('SELECT * FROM support_case_submissions WHERE customer_id=? AND request_id=?',(customer_id,request_id)).fetchone()
            if previous:
                if previous['order_id'] != order_id or previous['message'] != message:
                    raise CaseError('request_id_conflict')
                row = c.execute('SELECT * FROM support_cases WHERE case_id=?',(previous['case_id'],)).fetchone()
                c.commit()
                return {'created':False,'case':_public(row)}
            # A retry using a new key still cannot create a second open case.
            row = c.execute("SELECT * FROM support_cases WHERE customer_id=? AND order_id=? AND status='open'",(customer_id,order_id)).fetchone()
            created = row is None
            if created:
                assessment = assess_refund(order_id,customer_id,connection=c)
                if assessment['decision'] != 'staff_review':
                    raise CaseError('assessment_not_required')
                case_id = str(uuid4())
                c.execute('''INSERT INTO support_cases
                    (case_id,order_id,customer_id,message,status,created_at,assessment_json)
                    VALUES (?,?,?,?,'open',?,?)''',
                    (case_id,order_id,customer_id,message,datetime.now(timezone.utc).isoformat(),json.dumps(assessment)))
                row = c.execute('SELECT * FROM support_cases WHERE case_id=?',(case_id,)).fetchone()
            c.execute('INSERT INTO support_case_submissions VALUES (?,?,?,?,?)',(customer_id,request_id,order_id,message,row['case_id']))
            c.commit()
            return {'created':created,'case':_public(row)}
        except Exception:
            c.rollback()
            raise


def list_cases(customer_id=None, *, staff=False, status=None, limit=20, offset=0, db_path=None):
    if (not staff and not customer_id) or type(limit) is not int or not 1 <= limit <= 100 or type(offset) is not int or offset < 0 or status not in (None,'open','resolved'):
        raise CaseError('invalid_request')
    with closing(connect_existing(db_path,readonly=True)) as c:
        c.execute('BEGIN')
        if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='support_cases'").fetchone():
            return {'cases':[],'total':0,'has_more':False}
        filters, args = [], []
        if not staff:
            filters.append('customer_id=?');args.append(customer_id)
        if status:
            filters.append('status=?');args.append(status)
        where = ' WHERE '+ ' AND '.join(filters) if filters else ''
        total = c.execute('SELECT COUNT(*) FROM support_cases'+where,args).fetchone()[0]
        rows = c.execute('SELECT * FROM support_cases'+where+' ORDER BY created_at DESC,case_id DESC LIMIT ? OFFSET ?',args+[limit,offset]).fetchall()
        return {'cases':[_public(row,staff) for row in rows],'total':total,'has_more':offset+len(rows)<total}


def resolve_case(case_id, reviewer_id, reply, db_path=None):
    if not isinstance(reply,str) or not reply.strip() or len(reply.strip()) > 2000 or not reviewer_id:
        raise CaseError('invalid_request')
    with closing(connect_existing(db_path)) as c:
        try:
            c.execute('BEGIN IMMEDIATE')
            if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='support_cases'").fetchone():
                raise CaseError('case_not_found')
            row = c.execute('SELECT * FROM support_cases WHERE case_id=?',(case_id,)).fetchone()
            if row is None:
                raise CaseError('case_not_found')
            if row['status'] != 'open':
                raise CaseError('already_resolved')
            c.execute("UPDATE support_cases SET status='resolved',reviewer_id=?,reply=?,resolved_at=? WHERE case_id=?",
                      (reviewer_id,reply.strip(),datetime.now(timezone.utc).isoformat(),case_id))
            row = c.execute('SELECT * FROM support_cases WHERE case_id=?',(case_id,)).fetchone()
            c.commit()
            return {'case':_public(row,True),'refund_executed':False}
        except Exception:
            c.rollback()
            raise
