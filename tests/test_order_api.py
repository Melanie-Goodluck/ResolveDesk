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


class OrderAPITests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.db = Path(directory.name)/'test.sqlite3'
        migrate_orders(self.db, backup=False)
        initialize_auth(self.db)
        password = 'Synthetic test password only!'
        for name, role, customer in [('customer1','customer','CUST-001'),
                                     ('customer2','customer','CUST-002'),('staff1','staff',None)]:
            create_account(name,password,role,customer,self.db)
        self.tokens = {name: login(name,password,self.db)['access_token']
                       for name in ('customer1','customer2','staff1')}
        patcher=patch('database.DEFAULT_DB_PATH',self.db)
        patcher.start()
        self.addCleanup(patcher.stop)

    async def request(self, order='RD-1001', account='customer1', **kwargs):
        headers=kwargs.pop('headers',{})
        if account:
            headers['Authorization']='Bearer '+self.tokens[account]
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://testserver') as client:
            return await client.get('/api/orders/'+order,headers=headers,**kwargs)

    async def test_customer_can_read_own_order(self):
        response=await self.request()
        self.assertEqual(response.status_code,200)
        self.assertEqual(response.json()['order']['order_id'],'RD-1001')
        self.assertEqual(response.json()['order']['total_pence'],6500)
        self.assertEqual(response.headers['cache-control'],'no-store')
        self.assertNotIn('customer_id',response.json()['order'])

    async def test_other_customer_and_unknown_order_return_same_404(self):
        other, unknown=await self.request('RD-1003'), await self.request('RD-9999')
        self.assertEqual(other.status_code,404)
        self.assertEqual(unknown.status_code,404)
        self.assertEqual(other.json(),unknown.json())
        self.assertNotIn('8900',other.text)

    async def test_customer_two_can_read_own_order_but_not_customer_one(self):
        self.assertEqual((await self.request('RD-1003','customer2')).status_code,200)
        self.assertEqual((await self.request('RD-1001','customer2')).status_code,404)

    async def test_missing_or_revoked_session_is_denied(self):
        self.assertEqual((await self.request(account=None)).status_code,401)
        logout(self.tokens['customer1'],self.db)
        self.assertEqual((await self.request()).status_code,401)

    async def test_staff_cannot_use_customer_route(self):
        self.assertEqual((await self.request(account='staff1')).status_code,403)

    async def test_supplied_customer_identity_cannot_override_session(self):
        response=await self.request('RD-1003',params={'customer_id':'CUST-002'},
                                   headers={'X-Customer-ID':'CUST-002','X-Role':'staff'})
        self.assertEqual(response.status_code,404)

    async def test_malformed_order_id_is_rejected(self):
        self.assertEqual((await self.request('RD-nope')).status_code,422)

    async def test_reads_current_database_values_without_changing_them(self):
        with closing(sqlite3.connect(self.db)) as conn:
            conn.execute("UPDATE orders SET order_status='cancelled',refunded_pence=4200 WHERE order_id='RD-1002'")
            conn.commit()
            before=conn.execute('SELECT * FROM orders').fetchall()
        response=await self.request('RD-1002')
        self.assertEqual(response.json()['order']['order_status'],'cancelled')
        self.assertEqual(response.json()['order']['refunded_pence'],4200)
        with closing(sqlite3.connect(self.db)) as conn:
            self.assertEqual(conn.execute('SELECT * FROM orders').fetchall(),before)

    async def test_database_failure_returns_generic_service_error(self):
        with patch('api.get_order',side_effect=sqlite3.OperationalError('private database details')):
            response=await self.request()
        self.assertEqual(response.status_code,503)
        self.assertEqual(response.json(),{'detail':'Order service unavailable.'})


if __name__=='__main__':
    unittest.main()
