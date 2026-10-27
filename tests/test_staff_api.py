import sqlite3
import tempfile
import unittest
from pathlib import Path
from contextlib import closing
from unittest.mock import patch
import httpx
from api import app
from auth_store import initialize_auth, create_account, login, logout
from migrate_orders import migrate_orders
from approval_store import create_refund_proposal
from staff_decisions import decide_proposal


class StaffAPITests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.db=Path(temp.name)/'test.sqlite3';migrate_orders(self.db,backup=False);initialize_auth(self.db)
        self.users={};self.tokens={}
        for name,role,customer in [('customer1','customer','CUST-001'),('staff1','staff',None),('staff2','staff',None)]:
            self.users[name]=create_account(name,'Test password only!',role,customer,self.db)
            self.tokens[name]=login(name,'Test password only!',self.db)['access_token']
        self.pid=create_refund_proposal('RD-1002','CUST-001',self.db)['proposal']['proposal_id']
        patcher=patch('database.DEFAULT_DB_PATH',self.db);patcher.start();self.addCleanup(patcher.stop)
        self.body={'decision':'approved','reason':'Order is processing and not dispatched.','confirmed':True}

    async def request(self, suffix='', account='staff1', body=None, params=None):
        headers={'Authorization':'Bearer '+self.tokens[account]} if account else {}
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as c:
            return await c.request('POST' if body is not None else 'GET','/api/staff/proposals'+suffix,headers=headers,json=body,params=params)

    async def test_customer_and_anonymous_denied_every_route(self):
        for account,status in [('customer1',403),(None,401)]:
            for suffix,body in [('',None),('/'+self.pid,None),('/'+self.pid+'/decision',self.body)]:
                self.assertEqual((await self.request(suffix,account,body)).status_code,status)

    async def test_queue_and_detail_read_only(self):
        before=self.db.read_bytes()
        queue=await self.request();detail=await self.request('/'+self.pid)
        self.assertEqual(queue.status_code,200);self.assertEqual(queue.json()['total'],1)
        self.assertEqual(detail.json()['order']['order_id'],'RD-1002')
        self.assertEqual(detail.json()['stage'],'pending_approval')
        self.assertNotIn('assessment_json',detail.text)
        self.assertEqual(before,self.db.read_bytes())
        self.assertEqual(detail.headers['cache-control'],'no-store')

    async def test_approval_records_authenticated_identity_without_execution(self):
        r=await self.request('/'+self.pid+'/decision',body=self.body)
        self.assertEqual(r.status_code,200)
        self.assertEqual(r.json()['reviewer_id'],self.users['staff1']['user_id'])
        self.assertFalse(r.json()['refund_executed'])
        detail=(await self.request('/'+self.pid)).json()
        self.assertEqual(detail['stage'],'approved_not_executed');self.assertEqual(detail['decision']['reason'],self.body['reason'])
        self.assertEqual(detail['order']['refunded_pence'],0);self.assertEqual(detail['order']['order_status'],'processing')
        self.assertEqual((await self.request()).json()['total'],0)

    async def test_rejection_and_second_decision_preserve_first(self):
        r=await self.request('/'+self.pid+'/decision',body={**self.body,'decision':'rejected'})
        self.assertEqual(r.status_code,200)
        r=await self.request('/'+self.pid+'/decision',account='staff2',body=self.body)
        self.assertEqual(r.status_code,409)
        detail=(await self.request('/'+self.pid)).json()
        self.assertEqual(detail['stage'],'rejected');self.assertEqual(detail['decision']['reviewer_id'],self.users['staff1']['user_id'])

    async def test_changed_order_blocks_approval_but_allows_rejection(self):
        with closing(sqlite3.connect(self.db)) as c:
            c.execute("UPDATE orders SET order_status='shipped' WHERE order_id='RD-1002'");c.commit()
        self.assertEqual((await self.request('/'+self.pid+'/decision',body=self.body)).status_code,409)
        self.assertEqual((await self.request('/'+self.pid)).json()['stage'],'pending_approval')
        self.assertEqual((await self.request('/'+self.pid+'/decision',body={**self.body,'decision':'rejected'})).status_code,200)

    async def test_payload_cannot_spoof_reviewer_or_bypass_confirmation(self):
        for extra in ({'reviewer_id':'fake'},{'reason':'   '},{'confirmed':False},{'confirmed':'true'},{'decision':'executed'},{'reason':'x'*1001}):
            self.assertEqual((await self.request('/'+self.pid+'/decision',body={**self.body,**extra})).status_code,422)
        self.assertEqual((await self.request('/'+self.pid)).json()['stage'],'pending_approval')

    async def test_unknown_and_invalid_pages(self):
        self.assertEqual((await self.request('/unknown')).status_code,404)
        self.assertEqual((await self.request('/unknown/decision',body=self.body)).status_code,404)
        for params in ({'limit':0},{'limit':101},{'offset':-1}):
            self.assertEqual((await self.request(params=params)).status_code,422)
        self.assertEqual((await self.request(params={'limit':1,'offset':1})).json()['proposals'],[])

    async def test_revoked_and_changed_role_block_decision(self):
        logout(self.tokens['staff1'],self.db)
        self.assertEqual((await self.request('/'+self.pid+'/decision',body=self.body)).status_code,401)
        with closing(sqlite3.connect(self.db)) as c:
            c.execute("UPDATE auth_users SET role='customer',customer_id='CUST-001' WHERE username='staff2'");c.commit()
        self.assertEqual((await self.request('/'+self.pid+'/decision',account='staff2',body=self.body)).status_code,403)

    async def test_database_errors_do_not_leak_details(self):
        with patch('staff_workspace.pending_page',side_effect=sqlite3.OperationalError('secret path')):
            r=await self.request()
        self.assertEqual(r.status_code,503);self.assertNotIn('secret path',r.text)
        with patch('staff_decisions.decide_proposal',side_effect=sqlite3.OperationalError('secret path')):
            r=await self.request('/'+self.pid+'/decision',body=self.body)
        self.assertEqual(r.status_code,503);self.assertNotIn('secret path',r.text)

    async def test_staff_assets_public_but_contain_no_records(self):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as c:
            for path in ['/staff','/static/staff.js','/static/staff-controller.js','/static/staff.css']:
                r=await c.get(path);self.assertEqual(r.status_code,200);self.assertNotIn(self.pid,r.text)

    async def test_two_simultaneous_decisions_only_one_wins(self):
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=2) as pool:
            results=list(pool.map(lambda decision:decide_proposal(self.pid,decision,'test-staff','Reviewed',self.db),['approved','rejected']))
        self.assertEqual(sum(r['ok'] for r in results),1)
        with closing(sqlite3.connect(self.db)) as c:
            self.assertEqual(c.execute('SELECT COUNT(*) FROM proposal_decisions').fetchone()[0],1)

    async def test_empty_database_queue_without_proposal_tables(self):
        with closing(sqlite3.connect(self.db)) as c:
            c.execute('DROP TABLE refund_proposals');c.commit()
        self.assertEqual((await self.request()).json()['total'],0)
        self.assertEqual((await self.request('/unknown/decision',body=self.body)).status_code,404)
