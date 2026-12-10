import importlib.util
import os
from pathlib import Path
import time
from uuid import uuid4
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from public_demo import DemoLimit


class PublicDemoTests(unittest.TestCase):
    def setUp(self):
        spec = importlib.util.spec_from_file_location('public_test_api', Path(__file__).resolve().parents[1] / 'api.py')
        module = importlib.util.module_from_spec(spec)
        with patch.dict(os.environ, {'RESOLVEDESK_PUBLIC_DEMO': '1'}):
            spec.loader.exec_module(module)
        self.app = module.app
        self.client = TestClient(self.app)
        self.client.__enter__()
        self.addCleanup(self.client.__exit__, None, None, None)
        self.a = self.client.post('/api/demo/start').json()['workspace']
        self.b = self.client.post('/api/demo/start').json()['workspace']

    def role(self, workspace, role='customer'):
        headers = {'X-Demo-Workspace': workspace}
        r = self.client.post('/api/demo/role', headers=headers, json={'role': role})
        self.assertEqual(r.status_code, 200, r.text)
        return {**headers, 'Authorization': 'Bearer '+r.json()['access_token']}

    def test_roles_and_cross_workspace_tokens(self):
        a = self.role(self.a)
        self.assertEqual(self.client.get('/api/orders', headers=a).status_code, 200)
        self.assertEqual(self.client.get('/api/staff/proposals', headers=a).status_code, 403)
        self.assertEqual(self.client.get('/api/orders', headers={**a, 'X-Demo-Workspace': self.b}).status_code, 401)
        staff = self.role(self.a, 'staff')
        self.assertEqual(self.client.get('/api/orders', headers=a).status_code, 401)
        self.assertEqual(self.client.get('/api/staff/proposals', headers=staff).status_code, 200)

    def test_refund_workflow_isolated_between_visitors(self):
        a, b = self.role(self.a), self.role(self.b)
        terms = {'confirmed': True, 'amount_pence': 4200, 'currency': 'GBP', 'policy_version': 'demo-v1'}
        r = self.client.post('/api/orders/RD-1002/refund-proposals', headers=a, json=terms)
        self.assertEqual(r.status_code, 200, r.text)
        pid = r.json()['proposal']['proposal_id']
        staff = self.role(self.a, 'staff')
        r = self.client.post('/api/staff/proposals/'+pid+'/decision', headers=staff,
                             json={'confirmed': True, 'decision': 'approved', 'reason': 'Demo review.'})
        self.assertEqual(r.status_code, 200, r.text)
        r = self.client.post('/api/staff/proposals/'+pid+'/execute', headers=staff,
                             json={**terms, 'order_id': 'RD-1002'})
        self.assertEqual(r.status_code, 200, r.text)
        a = self.role(self.a)
        self.assertEqual(self.client.get('/api/orders/RD-1002', headers=a).json()['order']['order_status'], 'cancelled')
        self.assertEqual(self.client.get('/api/orders/RD-1002', headers=b).json()['order']['order_status'], 'processing')
        other_staff = self.role(self.b, 'staff')
        self.assertEqual(self.client.get('/api/staff/proposals/'+pid, headers=other_staff).status_code, 404)

    def test_case_reply_stays_in_visitor_workspace(self):
        a, b = self.role(self.a), self.role(self.b)
        body = {'order_id': 'RD-1001', 'message': 'Please review this delay.',
                'request_id': str(uuid4()), 'confirmed': True}
        r = self.client.post('/api/support/cases', headers=a, json=body)
        self.assertEqual(r.status_code, 200, r.text)
        case_id = r.json()['case']['case_id']
        staff = self.role(self.a, 'staff')
        r = self.client.post('/api/staff/cases/'+case_id+'/resolve', headers=staff,
                             json={'confirmed': True, 'reply': 'Demo reply.'})
        self.assertEqual(r.status_code, 200, r.text)
        a = self.role(self.a)
        self.assertEqual(self.client.get('/api/support/cases', headers=a).json()['cases'][0]['status'], 'resolved')
        self.assertEqual(self.client.get('/api/support/cases', headers=b).json()['cases'], [])

    def test_expiry_input_limits_and_ai_unavailable(self):
        a = self.role(self.a)
        with patch.dict(os.environ, {'GROQ_API_KEY': ''}):
            r = self.client.post('/api/support/investigate', headers=a, json={'question': 'Where is RD-1001?'})
        self.assertEqual(r.status_code, 503)
        self.assertIn('not configured', r.text)
        self.assertEqual(self.client.post('/api/demo/role', headers=a, content=b'x'*16001).status_code, 413)
        self.assertEqual(self.client.post('/api/auth/login', json={}).status_code, 403)
        self.assertEqual(self.client.get('/api/products').status_code, 401)
        store = self.app.state.demo_store
        store.workspaces[store.key(self.a)]['expires'] = time.monotonic()-1
        self.assertEqual(self.client.get('/api/orders', headers=a).status_code, 401)

    def test_capacity_and_global_ai_limits(self):
        store = self.app.state.demo_store
        store.capacity = 2
        self.assertEqual(self.client.post('/api/demo/start').status_code, 429)
        for _ in range(3):
            store.allow_ai(self.a)
        with self.assertRaises(DemoLimit):
            store.allow_ai(self.b)

    def test_public_headers_and_local_mode(self):
        r = self.client.get('/api/demo/meta')
        self.assertTrue(r.json()['public_demo'])
        self.assertEqual(r.headers['cache-control'], 'no-store')
        self.assertIn("frame-ancestors 'none'", r.headers['content-security-policy'])
        from api import app
        self.assertFalse(hasattr(app.state, 'demo_store'))
