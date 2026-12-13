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

    def test_checkout_is_atomic_scoped_and_retryable(self):
        a, b = self.role(self.a), self.role(self.b)
        url = '/api/orders/checkout'
        cart = dict(items=[dict(product_id='PRD-002', quantity=2), dict(product_id='PRD-004', quantity=1)],
                    request_id=str(uuid4()), confirmed=True, total_pence=7200)
        for change in [dict(confirmed=False), dict(total_pence=1), dict(customer_id='CUST-002'),
                       dict(items=[dict(product_id='PRD-999', quantity=1)]),
                       dict(items=[dict(product_id='PRD-002', quantity=-1)])]:
            self.assertIn(self.client.post(url, headers=a, json=cart | change).status_code, (409, 422))
        self.assertEqual(self.client.get('/api/orders', headers=a).json()['total'], 3)
        first = self.client.post(url, headers=a, json=cart)
        self.assertEqual(first.status_code, 200, first.text)
        oid = first.json()['order_id']
        self.assertEqual(self.client.post(url, headers=a, json=cart).json(), first.json())
        self.assertEqual(self.client.post(url, headers=a, json=cart | dict(total_pence=1)).status_code, 409)
        page = self.client.get('/api/orders?newest=true', headers=a).json()
        self.assertEqual(page['total'], 4)
        self.assertEqual(page['orders'][0]['products'], ['Wireless Mouse × 2', 'USB-C Hub'])
        self.assertEqual(self.client.get('/api/orders/'+oid+'/items', headers=a).json()['total_pence'], 7200)
        self.assertEqual(self.client.get('/api/orders/'+oid, headers=b).status_code, 404)
        terms = dict(confirmed=True, amount_pence=7200, currency='GBP', policy_version='demo-v1')
        r = self.client.post('/api/orders/'+oid+'/refund-proposals', headers=a, json=terms)
        self.assertEqual(r.status_code, 200, r.text)
        staff = self.role(self.a, 'staff')
        self.assertEqual(self.client.post(url, headers=staff, json=cart).status_code, 403)
        path = '/api/staff/proposals/'+r.json()['proposal']['proposal_id']
        approval = dict(confirmed=True, decision='approved', reason='Not dispatched.')
        self.assertEqual(self.client.post(path+'/decision', headers=staff, json=approval).status_code, 200)
        self.assertEqual(self.client.post(path+'/execute', headers=staff, json=terms | dict(order_id=oid)).status_code, 200)
        a = self.role(self.a)
        order = self.client.get('/api/orders/'+oid, headers=a).json()['order']
        self.assertEqual((order['order_status'], order['refunded_pence']), ('cancelled', 7200))

    def test_name_matches_only_owned_purchases_and_asks_on_repeats(self):
        from types import SimpleNamespace as NS
        a = self.role(self.a)

        def ask(question):
            return self.client.post('/api/support/investigate', headers=a, json={'question': question}).json()

        with patch.dict(os.environ, {'GROQ_API_KEY': 'mock'}), patch('hosted_model.HostedClient.chat') as chat:
            hidden = ask('Where is my Mechanical Keyboard?')
            self.assertNotIn('RD-1003', str(hidden))
            self.assertEqual(hidden['outcome'], 'order_unavailable')
            chat.assert_not_called()
            def reply(name, oid):
                call = NS(function=NS(name=name, arguments={'order_id': oid}))
                return NS(done_reason='stop', message=NS(content='', tool_calls=[call]))
            chat.return_value = reply('lookup_order', 'RD-1001')
            self.assertIn('delayed', ask('Where is my laptop stand?')['answer'])
            chat.return_value = reply('check_refund', 'RD-1002')
            self.assertIn('whole order RD-1002', ask('Can I return my USB C hub?')['answer'])
            cart = dict(items=[dict(product_id='PRD-002', quantity=1)], total_pence=1500,
                        request_id=str(uuid4()), confirmed=True)
            oid = self.client.post('/api/orders/checkout', headers=a, json=cart).json()['order_id']
            clarification = ask('Where is my Wireless Mouse?')
            self.assertIn(oid, clarification['answer'])
            self.assertIn('RD-1001', clarification['answer'])
            self.assertIsNone(clarification['tool_used'])
            self.assertEqual(chat.call_count, 2)
            chat.return_value = reply('lookup_order', oid)
            self.assertIn('processing', ask('Where is my mouse '+oid+'?')['answer'])

    def test_product_refund_status_tracks_approval_separately_from_execution(self):
        from types import SimpleNamespace as NS
        customer = self.role(self.a)
        cart = dict(items=[dict(product_id='PRD-005', quantity=1)], total_pence=5900,
                    request_id=str(uuid4()), confirmed=True)
        oid = self.client.post('/api/orders/checkout', headers=customer, json=cart).json()['order_id']
        terms = dict(confirmed=True, amount_pence=5900, currency='GBP', policy_version='demo-v1')
        proposal = self.client.post('/api/orders/'+oid+'/refund-proposals', headers=customer, json=terms)
        path = '/api/staff/proposals/'+proposal.json()['proposal']['proposal_id']

        def ask(tool, stage):
            call = NS(function=NS(name=tool, arguments={'order_id': oid}))
            reply = NS(done_reason='stop', message=NS(content='', tool_calls=[call]))
            with patch.dict(os.environ, {'GROQ_API_KEY': 'mock'}), patch('hosted_model.HostedClient.chat', return_value=reply):
                r = self.client.post('/api/support/investigate', headers=customer,
                                     json={'question': 'Has my Mechanical Keyboard been refunded?'})
            self.assertEqual(r.status_code, 200, r.text)
            data = r.json()
            self.assertEqual(data['actions_performed'], [])
            self.assertEqual(data['evidence'], {'order_id': oid, 'refund_status': stage})
            self.assertIn('£59.00', data['answer'])
            return data['answer']

        self.assertIn('awaiting', ask('lookup_order', 'pending_approval'))
        staff = self.role(self.a, 'staff')
        decision = dict(confirmed=True, decision='approved', reason='Not dispatched.')
        self.assertEqual(self.client.post(path+'/decision', headers=staff, json=decision).status_code, 200)
        customer = self.role(self.a)
        self.assertIn('not been issued', ask('check_refund', 'approved_not_executed'))
        order = self.client.get('/api/orders/'+oid, headers=customer).json()['order']
        self.assertEqual(order['refunded_pence'], 0)
        staff = self.role(self.a, 'staff')
        self.assertEqual(self.client.post(path+'/execute', headers=staff, json=terms | dict(order_id=oid)).status_code, 200)
        customer = self.role(self.a)
        self.assertIn('completed', ask('check_refund', 'simulated_completed'))
