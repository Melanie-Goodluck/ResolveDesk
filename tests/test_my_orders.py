import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
import httpx
from api import app
from auth_store import initialize_auth, create_account, login, logout
from migrate_orders import migrate_orders
from order_tools import list_customer_orders


class MyOrdersTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.db = Path(temp.name) / 'test.sqlite3'
        migrate_orders(self.db, backup=False)
        initialize_auth(self.db)
        password = 'Synthetic test password only!'
        self.tokens = {}
        for name,role,customer in [('customer1','customer','CUST-001'),
                                   ('customer2','customer','CUST-002'),('staff1','staff',None)]:
            create_account(name,password,role,customer,self.db)
            self.tokens[name] = login(name,password,self.db)['access_token']
        patcher = patch('database.DEFAULT_DB_PATH',self.db)
        patcher.start()
        self.addCleanup(patcher.stop)

    async def get(self,account='customer1',params=None,headers=None):
        headers = dict(headers or {})
        if account:
            headers['Authorization'] = 'Bearer '+self.tokens[account]
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as c:
            return await c.get('/api/orders',params=params,headers=headers)

    async def test_customer_gets_only_own_orders_and_count(self):
        r = await self.get()
        self.assertEqual(r.status_code,200)
        self.assertEqual([o['order_id'] for o in r.json()['orders']],['RD-1001','RD-1002','RD-1004'])
        self.assertEqual(r.json()['total'],3)
        self.assertFalse(r.json()['has_more'])
        self.assertNotIn('customer_id',r.text)
        self.assertEqual(r.headers['cache-control'],'no-store')

    async def test_second_customer_and_spoofed_identity(self):
        r = await self.get('customer2',{'customer_id':'CUST-001'}, {'X-Customer-ID':'CUST-001'})
        self.assertEqual(r.status_code,200)
        self.assertEqual([o['order_id'] for o in r.json()['orders']],['RD-1003'])
        self.assertEqual(r.json()['total'],1)

    async def test_missing_revoked_and_staff_sessions_denied(self):
        self.assertEqual((await self.get(None)).status_code,401)
        self.assertEqual((await self.get('staff1')).status_code,403)
        logout(self.tokens['customer1'],self.db)
        self.assertEqual((await self.get()).status_code,401)

    async def test_pagination_preserves_order_and_customer_total(self):
        ids=[]
        for offset in range(3):
            r=await self.get(params={'limit':1,'offset':offset})
            data=r.json()
            self.assertEqual(r.status_code,200)
            self.assertEqual(data['total'],3)
            self.assertEqual(data['has_more'],offset<2)
            ids.extend(o['order_id'] for o in data['orders'])
        self.assertEqual(ids,['RD-1001','RD-1002','RD-1004'])
        r=await self.get(params={'limit':1,'offset':99})
        self.assertEqual(r.json()['orders'],[])
        self.assertFalse(r.json()['has_more'])

    async def test_invalid_page_parameters_rejected(self):
        for params in ({'limit':0},{'limit':101},{'limit':1.5},{'offset':-1},{'offset':'bad'}):
            with self.subTest(params=params):
                self.assertEqual((await self.get(params=params)).status_code,422)

    async def test_customer_with_no_orders_gets_empty_list(self):
        with closing(sqlite3.connect(self.db)) as conn:
            with conn:
                conn.execute("DELETE FROM orders WHERE customer_id='CUST-002'")
        r=await self.get('customer2')
        self.assertEqual(r.status_code,200)
        self.assertEqual(r.json(),{'orders':[],'total':0,'limit':20,'offset':0,'has_more':False})

    async def test_reads_current_refund_without_mutating_orders(self):
        with closing(sqlite3.connect(self.db)) as conn:
            with conn:
                conn.execute("UPDATE orders SET order_status='cancelled',refunded_pence=4200 WHERE order_id='RD-1002'")
            before=conn.execute('SELECT * FROM orders ORDER BY order_id').fetchall()
        r=await self.get()
        order=next(o for o in r.json()['orders'] if o['order_id']=='RD-1002')
        self.assertEqual((order['order_status'],order['refunded_pence']),('cancelled',4200))
        with closing(sqlite3.connect(self.db)) as conn:
            self.assertEqual(conn.execute('SELECT * FROM orders ORDER BY order_id').fetchall(),before)

    async def test_database_error_returns_generic_response(self):
        with patch('api.list_customer_orders',side_effect=sqlite3.OperationalError('private path')):
            r=await self.get()
        self.assertEqual(r.status_code,503)
        self.assertEqual(r.json(),{'detail':'Order service unavailable.'})

    async def test_store_rejects_invalid_identity_and_bounds(self):
        for customer,kwargs in [('',{}),(None,{}),('CUST-001',{'limit':True}),
                                ('CUST-001',{'offset':-1}),('CUST-001',{'limit':101})]:
            with self.assertRaises(ValueError):
                list_customer_orders(customer,self.db,**kwargs)
