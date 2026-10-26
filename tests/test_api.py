import unittest

import httpx

from api import app


class APITests(unittest.IsolatedAsyncioTestCase):
    async def test_liveness_returns_successful_json_response(self):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url='http://testserver'
        ) as client:
            response = await client.get('/api/health/live')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {'status': 'ok', 'service': 'ResolveDesk'})
        self.assertIn('application/json', response.headers['content-type'])

    async def test_health_endpoint_rejects_post(self):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url='http://testserver'
        ) as client:
            response = await client.post('/api/health/live', json={'status': 'changed'})
        self.assertEqual(response.status_code, 405)


if __name__ == '__main__':
    unittest.main()
