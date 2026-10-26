import sqlite3
import tempfile
import unittest
from pathlib import Path
from contextlib import closing
from unittest.mock import patch
import httpx
from api import app
from auth_store import initialize_auth, create_account, login
from migrate_orders import migrate_orders
from migrate_products import migrate_products
from add_demo_order import add_demo_order


class RefundAPITests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.db=Path(temp.name)/'test.sqlite3'
        migrate_orders(self.db,backup=False);migrate_products(self.db,backup=False)
        add_demo_order(self.db,backup=False);initialize_auth(self.db)
        self.tokens={}
        for name,role,customer in [('customer1','customer','CUST-001'),('customer2','customer','CUST-002'),('staff1','staff',None)]:
            create_account(name,'Test password only!',role,customer,self.db)
            self.tokens[name]=login(name,'Test password only!',self.db)['access_token']
        patcher=patch('database.DEFAULT_DB_PATH',self.db);patcher.start();self.addCleanup(patcher.stop)
        self.body={'confirmed':True,'amount_pence':3500,'currency':'GBP','policy_version':'demo-v1'}

    async def request(self, *, post=False, order='RD-1005', account='customer1', body=None):
        headers={'Authorization':'Bearer '+self.tokens[account]} if account else {}
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as client:
            url='/api/orders/'+order+('/refund-proposals' if post else '/refund-assessment')
            return await client.request('POST' if post else 'GET',url,headers=headers,json=(body if body is not None else self.body) if post else None)

    async def test_assessment_is_read_only_and_submission_pending(self):
        before=self.db.read_bytes()
        r=await self.request();self.assertEqual(r.status_code,200)
        self.assertEqual(r.json()['proposed_amount_pence'],3500);self.assertEqual(before,self.db.read_bytes())
        r=await self.request(post=True);self.assertEqual(r.status_code,200)
        self.assertTrue(r.json()['created']);self.assertEqual(r.json()['proposal']['status'],'pending_approval')
        self.assertFalse(r.json()['refund_executed']);self.assertEqual(r.headers['cache-control'],'no-store')
        self.assertNotIn('assessment_json',r.text);self.assertNotIn('customer_id',r.text)
        with closing(sqlite3.connect(self.db)) as c:
            self.assertEqual(c.execute("SELECT order_status,refunded_pence FROM orders WHERE order_id='RD-1005'").fetchone(),('processing',0))

    async def test_retry_returns_same_request(self):
        a=await self.request(post=True);b=await self.request(post=True)
        self.assertFalse(b.json()['created']);self.assertEqual(a.json()['proposal'],b.json()['proposal'])

    async def test_auth_and_ownership_on_both_routes(self):
        for post in (False,True):
            for account,status in [(None,401),('staff1',403),('customer2',404)]:
                self.assertEqual((await self.request(post=post,account=account)).status_code,status)
            a=await self.request(post=post,order='RD-1003');b=await self.request(post=post,order='RD-9999')
            self.assertEqual(a.status_code,404);self.assertEqual(a.json(),b.json())

    async def test_explicit_strict_confirmation_and_no_identity_override(self):
        for patch_body in ({'confirmed':False},{'confirmed':'true'},{'amount_pence':True},{'customer_id':'CUST-002'},{'status':'approved'}):
            self.assertEqual((await self.request(post=True,body={**self.body,**patch_body})).status_code,422)

    async def test_changed_terms_and_ineligible_orders_block_submission(self):
        for patch_body in ({'amount_pence':1},{'policy_version':'old'}):
            self.assertEqual((await self.request(post=True,body={**self.body,**patch_body})).status_code,409)
        with closing(sqlite3.connect(self.db)) as c:
            c.execute("UPDATE orders SET total_pence=3600 WHERE order_id='RD-1005'");c.commit()
        self.assertEqual((await self.request(post=True)).status_code,409)
        for order in ('RD-1001','RD-1004'):
            self.assertEqual((await self.request(post=True,order=order)).status_code,409)
        with closing(sqlite3.connect(self.db)) as c:
            self.assertEqual(c.execute('SELECT COUNT(*) FROM refund_proposals').fetchone()[0],0)

    async def test_database_error_is_generic(self):
        with patch('approval_store.create_refund_proposal',side_effect=sqlite3.OperationalError('secret path')):
            r=await self.request(post=True)
        self.assertEqual(r.status_code,503);self.assertNotIn('secret path',r.text)


class DemoOrderTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.db=Path(temp.name)/'test.sqlite3'
        migrate_orders(self.db,backup=False);migrate_products(self.db,backup=False)

    def test_add_backup_and_repeat_preserve_changes(self):
        before=self.db.read_bytes();r=add_demo_order(self.db)
        self.assertTrue(r['created']);self.assertTrue(Path(r['backup']).exists())
        with closing(sqlite3.connect(r['backup'])) as c:
            self.assertEqual(c.execute('SELECT COUNT(*) FROM orders').fetchone()[0],4)
        with closing(sqlite3.connect(self.db)) as c:
            c.execute("UPDATE orders SET order_status='cancelled',refunded_pence=3500 WHERE order_id='RD-1005'");c.commit()
            orders=c.execute('SELECT * FROM orders ORDER BY order_id').fetchall()
        self.assertFalse(add_demo_order(self.db,backup=False)['created'])
        with closing(sqlite3.connect(self.db)) as c:
            self.assertEqual(c.execute('SELECT * FROM orders ORDER BY order_id').fetchall(),orders)

    def test_simultaneous_submissions_create_one_pending_request(self):
        from concurrent.futures import ThreadPoolExecutor
        from approval_store import create_refund_proposal
        add_demo_order(self.db,backup=False)
        terms={'proposed_amount_pence':3500,'currency':'GBP','policy_version':'demo-v1'}
        with ThreadPoolExecutor(max_workers=2) as pool:
            results=list(pool.map(lambda _:create_refund_proposal('RD-1005','CUST-001',self.db,expected_terms=terms),range(2)))
        self.assertEqual(sum(r['created'] for r in results),1)
        self.assertEqual(results[0]['proposal']['proposal_id'],results[1]['proposal']['proposal_id'])

    def test_collision_is_not_overwritten(self):
        add_demo_order(self.db,backup=False)
        with closing(sqlite3.connect(self.db)) as c:
            c.execute("UPDATE orders SET customer_id='CUST-002' WHERE order_id='RD-1005'");c.commit()
        before=self.db.read_bytes()
        with self.assertRaises(ValueError):add_demo_order(self.db,backup=False)
        self.assertEqual(self.db.read_bytes(),before)
