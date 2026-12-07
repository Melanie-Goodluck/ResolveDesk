import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
import httpx
from api import app, current_user
from database import connect_existing
from migrate_orders import migrate_orders
from migrate_products import migrate_products, SEED_PATH
from catalogue_store import list_products, get_order_items


class ProductMigrationTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db=Path(tmp.name)/'test.sqlite3'
        migrate_orders(self.db,backup=False)

    def query(self,sql,args=()):
        with closing(connect_existing(self.db)) as c:
            with c:
                return [dict(r) for r in c.execute(sql,args).fetchall()]

    def seed(self,change):
        data=json.loads(SEED_PATH.read_text())
        change(data)
        path=self.db.parent/'bad.json'
        path.write_text(json.dumps(data))
        return path

    def test_first_import_and_repeat(self):
        first=migrate_products(self.db,backup=False)
        self.assertEqual((first['inserted_products'],first['inserted_order_items']),(12,6))
        second=migrate_products(self.db,backup=False)
        self.assertEqual((second['inserted_products'],second['inserted_order_items']),(0,0))
        self.assertEqual(second['total_order_items'],6)

    def test_upgrade_six_to_twelve_preserves_orders_and_prices(self):
        migrate_products(self.db,backup=False)
        self.query("DELETE FROM products WHERE product_id > 'PRD-006'")
        self.query("UPDATE products SET price_pence=9999 WHERE product_id='PRD-001'")
        self.query("UPDATE orders SET order_status='cancelled',refunded_pence=4200 WHERE order_id='RD-1002'")
        orders=self.query('SELECT * FROM orders')
        items=self.query('SELECT * FROM order_items')
        result=migrate_products(self.db,backup=False)
        self.assertEqual(result['inserted_products'],6)
        self.assertEqual(result['inserted_order_items'],0)
        self.assertEqual(self.query('SELECT * FROM orders'),orders)
        self.assertEqual(self.query('SELECT * FROM order_items'),items)
        self.assertEqual(list_products(self.db)['products'][0]['price_pence'],9999)

    def test_items_match_all_order_totals(self):
        migrate_products(self.db,backup=False)
        for order in self.query('SELECT * FROM orders'):
            result=get_order_items(order['order_id'],order['customer_id'],self.db)
            self.assertEqual(result['total_pence'],order['total_pence'])
        items=get_order_items('RD-1001','CUST-001',self.db)['items']
        self.assertEqual(items[1]['quantity'],2)
        self.assertEqual(items[1]['line_total_pence'],3000)

    def test_current_product_change_preserves_historical_items_and_rerun(self):
        migrate_products(self.db,backup=False)
        before=get_order_items('RD-1001','CUST-001',self.db)
        self.query("UPDATE products SET name='New name',price_pence=9999 WHERE product_id='PRD-001'")
        migrate_products(self.db,backup=False)
        self.assertEqual(get_order_items('RD-1001','CUST-001',self.db),before)
        self.assertEqual(list_products(self.db)['products'][0]['price_pence'],9999)

    def test_backup_and_existing_history_preserved(self):
        self.query("UPDATE orders SET order_status='cancelled',refunded_pence=4200 WHERE order_id='RD-1002'")
        self.query('CREATE TABLE history_sentinel (event TEXT)')
        self.query("INSERT INTO history_sentinel VALUES ('approved and executed')")
        orders=self.query('SELECT * FROM orders')
        result=migrate_products(self.db)
        self.assertEqual(self.query('SELECT * FROM orders'),orders)
        self.assertEqual(self.query('SELECT * FROM history_sentinel'),[{'event':'approved and executed'}])
        with closing(sqlite3.connect(result['backup'])) as c:
            self.assertEqual(c.execute('SELECT event FROM history_sentinel').fetchone()[0],'approved and executed')
            self.assertEqual(c.execute("SELECT count(*) FROM sqlite_master WHERE name='products'").fetchone()[0],0)

    def test_real_approval_execution_and_accounts_survive(self):
        from approval_store import create_refund_proposal
        from staff_decisions import decide_proposal
        from refund_execution import execute_simulated_refund
        from auth_store import initialize_auth, create_account, login, resolve_session
        from workflow_history import get_workflow_history
        proposal=create_refund_proposal('RD-1002','CUST-001',self.db)['proposal']['proposal_id']
        decide_proposal(proposal,'approved','demo-staff','Reviewed',self.db)
        execute_simulated_refund(proposal,'demo-staff',self.db)
        initialize_auth(self.db)
        create_account('customer1','Synthetic test password only!','customer','CUST-001',self.db)
        token=login('customer1','Synthetic test password only!',self.db)['access_token']
        history=get_workflow_history(proposal,self.db)
        identity=resolve_session(token,self.db)
        for _ in range(2):
            migrate_products(self.db,backup=False)
        self.assertEqual(get_workflow_history(proposal,self.db),history)
        self.assertEqual(resolve_session(token,self.db),identity)
        self.assertFalse(execute_simulated_refund(proposal,'demo-staff',self.db)['executed_now'])
        self.assertEqual(get_order_items('RD-1002','CUST-001',self.db)['total_pence'],4200)

    def test_mismatched_total_rolls_back_all_new_tables(self):
        self.query("UPDATE orders SET total_pence=6600 WHERE order_id='RD-1001'")
        with self.assertRaises(ValueError):
            migrate_products(self.db,backup=False)
        self.assertEqual(self.query("SELECT name FROM sqlite_master WHERE name IN ('products','order_items')"),[])

    def test_wrong_owner_rolls_back(self):
        seed=self.seed(lambda d:d['orders'][-1].update(customer_id='CUST-002'))
        with self.assertRaises(ValueError): migrate_products(self.db,seed,backup=False)
        self.assertEqual(self.query("SELECT name FROM sqlite_master WHERE name='products'"),[])

    def test_invalid_seed_quantities_rejected_before_write(self):
        for value in (0,-1,True,1.5):
            with self.subTest(value=value):
                seed=self.seed(lambda d:d['orders'][0]['items'][0].update(quantity=value))
                with self.assertRaises(ValueError): migrate_products(self.db,seed,backup=False)
        self.assertEqual(self.query("SELECT name FROM sqlite_master WHERE name='products'"),[])

    def test_unknown_product_rejected(self):
        seed=self.seed(lambda d:d['orders'][0]['items'][0].update(product_id='PRD-999'))
        with self.assertRaises(ValueError): migrate_products(self.db,seed,backup=False)

    def test_missing_database_is_not_created(self):
        missing=self.db.parent/'missing.sqlite3'
        with self.assertRaises(RuntimeError): migrate_products(missing)
        self.assertFalse(missing.exists())

    def test_inaccessible_order_matches_unknown(self):
        migrate_products(self.db,backup=False)
        self.assertEqual(get_order_items('RD-1003','CUST-001',self.db),get_order_items('RD-9999','CUST-001',self.db))

    def test_inconsistent_existing_items_block_rerun(self):
        migrate_products(self.db,backup=False)
        self.query("UPDATE order_items SET quantity=3 WHERE order_id='RD-1001' AND line_number=2")
        with self.assertRaises(ValueError): migrate_products(self.db,backup=False)
        with self.assertRaises(RuntimeError): get_order_items('RD-1001','CUST-001',self.db)


class ProductAPITests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db=Path(tmp.name)/'test.sqlite3'
        migrate_orders(self.db,backup=False)
        migrate_products(self.db,backup=False)
        p=patch('database.DEFAULT_DB_PATH',self.db)
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(app.dependency_overrides.clear)

    async def get(self,path,customer=None,role='customer'):
        app.dependency_overrides.clear()
        if customer:
            app.dependency_overrides[current_user]=lambda:{'customer_id':customer,'role':role}
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as c:
            return await c.get(path)

    async def test_catalogue_public_and_excludes_customer_data(self):
        r=await self.get('/api/products')
        self.assertEqual(r.status_code,200)
        self.assertEqual(len(r.json()['products']),12)
        self.assertNotIn('customer_id',r.text)
        self.assertNotIn('RD-1001',r.text)

    async def test_customer_items_and_cache_policy(self):
        r=await self.get('/api/orders/RD-1001/items','CUST-001')
        self.assertEqual(r.status_code,200)
        self.assertEqual(r.json()['items'][0]['product_name'],'Everyday Laptop Stand')
        self.assertEqual(r.headers['cache-control'],'no-store')

    async def test_ownership_and_spoofed_query(self):
        other=await self.get('/api/orders/RD-1003/items?customer_id=CUST-002','CUST-001')
        unknown=await self.get('/api/orders/RD-9999/items','CUST-001')
        self.assertEqual((other.status_code,unknown.status_code),(404,404))
        self.assertEqual(other.json(),unknown.json())
        self.assertEqual((await self.get('/api/orders/RD-1003/items','CUST-002')).status_code,200)

    async def test_login_and_customer_role_required(self):
        self.assertEqual((await self.get('/api/orders/RD-1001/items')).status_code,401)
        self.assertEqual((await self.get('/api/orders/RD-1001/items','staff','staff')).status_code,403)

    async def test_unavailable_catalogue_and_items_return_generic_errors(self):
        with closing(connect_existing(self.db)) as c:
            with c:
                c.execute('DROP TABLE order_items')
                c.execute('DROP TABLE products')
        self.assertEqual((await self.get('/api/products')).status_code,503)
        r=await self.get('/api/orders/RD-1001/items','CUST-001')
        self.assertEqual(r.status_code,503)
        self.assertEqual(r.json(),{'detail':'Order items unavailable.'})

    async def test_public_product_detail_and_unknown(self):
        response=await self.get('/api/products/PRD-007')
        self.assertEqual(response.status_code,200)
        self.assertEqual(response.json()['product']['name'],'Monitor Riser')
        self.assertTrue(response.json()['details']['features'])
        self.assertNotIn('customer_id',response.text)
        self.assertEqual((await self.get('/api/products/PRD-999')).status_code,404)
        self.assertEqual((await self.get('/api/products/invalid')).status_code,422)

    async def test_detail_reads_current_price(self):
        with closing(connect_existing(self.db)) as conn:
            with conn: conn.execute("UPDATE products SET price_pence=4500 WHERE product_id='PRD-001'")
        response=await self.get('/api/products/PRD-001')
        self.assertEqual(response.json()['product']['price_pence'],4500)

    async def test_all_products_have_editorial_details_and_images(self):
        for product in list_products(self.db)['products']:
            product_id=product['product_id']
            with self.subTest(product_id=product_id):
                response=await self.get('/api/products/'+product_id)
                self.assertEqual(response.status_code,200)
                self.assertTrue(response.json()['details']['features'])
                image=await self.get('/static/products/'+product_id+'-ai.png')
                self.assertEqual(image.status_code,200)
                self.assertEqual(image.headers['content-type'],'image/png')
                self.assertTrue(image.content.startswith(b'\x89PNG\r\n\x1a\n'))

    async def test_detail_unavailable_does_not_expose_database_errors(self):
        with patch('catalogue_store.get_product',side_effect=sqlite3.OperationalError('private database path')):
            response=await self.get('/api/products/PRD-001')
        self.assertEqual(response.status_code,503)
        self.assertEqual(response.json(),{'detail':'Catalogue service unavailable.'})
