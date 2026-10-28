import sqlite3
import unittest
from contextlib import closing
from unittest.mock import patch
import httpx
import test_refund_api as fixtures
from api import app
from approval_store import create_refund_proposal
from staff_decisions import decide_proposal
from refund_execution import execute_simulated_refund
from auth_store import logout
from customer_requests import list_customer_requests


class RequestHistoryTests(unittest.IsolatedAsyncioTestCase):
    setUp=fixtures.RefundAPITests.setUp

    async def read(self,account='customer1',params=None):
        headers={'Authorization':'Bearer '+self.tokens[account]} if account else {}
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as c:
            return await c.get('/api/refund-requests',headers=headers,params=params)

    def proposal(self,order='RD-1005',customer='CUST-001'):
        return create_refund_proposal(order,customer,self.db)['proposal']['proposal_id']

    async def test_empty_and_missing_proposal_table_do_not_write(self):
        before=self.db.read_bytes()
        r=await self.read();self.assertEqual(r.status_code,200)
        self.assertEqual(r.json(),{'requests':[],'total':0,'has_more':False})
        self.assertEqual(before,self.db.read_bytes())

    async def test_pending_approved_completed_and_private_projection(self):
        pid=self.proposal()
        self.assertEqual((await self.read()).json()['requests'][0]['status'],'pending_approval')
        decide_proposal(pid,'approved','secret-reviewer','internal private reason',self.db)
        approved=(await self.read()).json()['requests'][0]
        self.assertEqual(approved['status'],'approved_not_executed');self.assertIsNone(approved['executed_at'])
        execute_simulated_refund(pid,'secret-executor',self.db)
        before=self.db.read_bytes();r=await self.read();p=r.json()['requests'][0]
        self.assertEqual(p['status'],'simulated_completed');self.assertEqual(p['amount_pence'],3500)
        self.assertTrue(p['executed_at']);self.assertTrue(p['simulated'])
        self.assertEqual(before,self.db.read_bytes());self.assertEqual(r.headers['cache-control'],'no-store')
        self.assertEqual(set(p),{'proposal_id','order_id','amount_pence','currency','status','created_at','decided_at','executed_at','simulated'})
        for private in ['secret-reviewer','secret-executor','internal private reason','assessment_json','CUST-001']:
            self.assertNotIn(private,r.text)

    async def test_rejection_is_reported_without_internal_reason(self):
        pid=self.proposal();decide_proposal(pid,'rejected','staff','private rejection notes',self.db)
        r=await self.read();self.assertEqual(r.json()['requests'][0]['status'],'rejected')
        self.assertNotIn('private rejection notes',r.text)

    async def test_ownership_spoofing_and_second_customer(self):
        one=self.proposal()
        with closing(sqlite3.connect(self.db)) as c:
            c.execute("UPDATE orders SET order_status='processing',delivery_status='not_dispatched',refunded_pence=0 WHERE order_id='RD-1003'");c.commit()
        two=self.proposal('RD-1003','CUST-002')
        r=await self.read(params={'customer_id':'CUST-002','proposal_id':two})
        self.assertEqual([p['proposal_id'] for p in r.json()['requests']],[one]);self.assertNotIn(two,r.text)
        r=await self.read('customer2');self.assertEqual([p['proposal_id'] for p in r.json()['requests']],[two])

    async def test_anonymous_staff_and_revoked_session_denied(self):
        for account,code in [(None,401),('staff1',403)]:
            r=await self.read(account);self.assertEqual(r.status_code,code);self.assertEqual(r.headers['cache-control'],'no-store')
        logout(self.tokens['customer1'],self.db)
        self.assertEqual((await self.read()).status_code,401)

    async def test_pagination_stable_and_invalid_bounds(self):
        a=self.proposal();b=self.proposal('RD-1002')
        allrows=(await self.read()).json()['requests']
        first=(await self.read(params={'limit':1})).json();second=(await self.read(params={'limit':1,'offset':1})).json()
        self.assertEqual(first['total'],2);self.assertTrue(first['has_more']);self.assertFalse(second['has_more'])
        self.assertEqual(first['requests']+second['requests'],allrows)
        self.assertEqual({p['proposal_id'] for p in allrows},{a,b})
        self.assertEqual((await self.read(params={'offset':100})).json()['requests'],[])
        for params in ({'limit':0},{'limit':101},{'offset':-1}):self.assertEqual((await self.read(params=params)).status_code,422)

    async def test_inconsistent_history_does_not_claim_completed(self):
        pid=self.proposal();decide_proposal(pid,'approved','staff','reviewed',self.db)
        execute_simulated_refund(pid,'staff',self.db)
        with closing(sqlite3.connect(self.db)) as c:
            c.execute('UPDATE refund_executions SET amount_pence=1');c.commit()
        p=(await self.read()).json()['requests'][0]
        self.assertEqual(p['status'],'status_unavailable');self.assertIsNone(p['executed_at'])
        with closing(sqlite3.connect(self.db)) as c:
            c.execute('DELETE FROM proposal_decisions');c.commit()
        self.assertEqual((await self.read()).json()['requests'][0]['status'],'status_unavailable')

    async def test_mismatched_order_owner_is_not_disclosed(self):
        self.proposal()
        with closing(sqlite3.connect(self.db)) as c:
            c.execute("UPDATE orders SET customer_id='CUST-002' WHERE order_id='RD-1005'");c.commit()
        self.assertEqual((await self.read()).json()['total'],0)
        self.assertEqual((await self.read('customer2')).json()['total'],0)

    async def test_database_error_is_generic(self):
        with patch('customer_requests.list_customer_requests',side_effect=sqlite3.OperationalError('secret path')):
            r=await self.read()
        self.assertEqual(r.status_code,503);self.assertNotIn('secret path',r.text)

    async def test_store_bounds_and_missing_database(self):
        for args in [('',20,0),('CUST-001',True,0),('CUST-001',20,-1)]:
            with self.assertRaises(ValueError):list_customer_requests(*args,db_path=self.db)
        missing=self.db.parent/'missing.sqlite3'
        with self.assertRaises(RuntimeError):list_customer_requests('CUST-001',db_path=missing)
        self.assertFalse(missing.exists())
