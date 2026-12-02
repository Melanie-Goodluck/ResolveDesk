import unittest
import httpx
from api import app


class CustomerWebTests(unittest.IsolatedAsyncioTestCase):
    async def request(self,path):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as c:
            return await c.get(path)

    async def test_home_serves_customer_interface_without_login(self):
        r=await self.request('/')
        self.assertEqual(r.status_code,200)
        self.assertIn('text/html',r.headers['content-type'])
        self.assertIn('My orders',r.text)
        self.assertEqual(r.headers['cache-control'],'no-store')

    async def test_local_styles_script_and_product_assets_load(self):
        for path in ['/static/auth-session.js','/static/shell.js','/static/styles.css','/static/app.js','/static/support-controller.js','/static/refund-controller.js','/static/request-history-controller.js','/static/favicon.svg']+[f'/static/products/PRD-{i:03}.svg' for i in range(1,7)]:
            with self.subTest(path=path):
                self.assertEqual((await self.request(path)).status_code,200)

    async def test_static_mount_does_not_expose_database_or_python(self):
        for path in ['/static/data/resolvedesk.sqlite3','/static/api.py','/static/%2e%2e/data/resolvedesk.sqlite3']:
            self.assertEqual((await self.request(path)).status_code,404)

    async def test_private_api_remains_protected_with_public_home(self):
        for path in ['/api/refund-requests','/api/orders','/api/orders/RD-1001','/api/orders/RD-1001/items']:
            self.assertEqual((await self.request(path)).status_code,401)
