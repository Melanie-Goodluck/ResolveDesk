import hashlib
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import httpx
from api import app
from auth_store import (initialize_auth, create_account, login, resolve_session,
                        PASSWORD_HASHER)
from migrate_orders import migrate_orders

PASSWORD = 'Only for automated tests 2026!'


class AuthenticationTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db = Path(self.temp.name) / 'test.sqlite3'
        migrate_orders(self.db, backup=False)
        initialize_auth(self.db)
        self.customer = create_account('customer1', PASSWORD, 'customer', 'CUST-001', self.db)
        self.staff = create_account('staff1', PASSWORD, 'staff', db_path=self.db)
        self.patcher = patch('database.DEFAULT_DB_PATH', self.db)
        self.patcher.start()
        self.addCleanup(self.patcher.stop)

    async def request(self, method, path, token=None, **kwargs):
        headers = kwargs.pop('headers', {})
        if token:
            headers['Authorization'] = f'Bearer {token}'
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://testserver') as client:
            return await client.request(method, path, headers=headers, **kwargs)

    def token(self, username='customer1'):
        return login(username, PASSWORD, self.db)['access_token']

    def sql(self, statement, values=()):
        with closing(sqlite3.connect(self.db)) as conn:
            result = conn.execute(statement, values).fetchall()
            conn.commit()
            return result

    async def test_login_and_identity_use_saved_customer(self):
        result = await self.request('POST', '/api/auth/login', json={'username':'customer1','password':PASSWORD})
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.headers['cache-control'], 'no-store')
        identity = await self.request('GET','/api/auth/me', result.json()['access_token'])
        self.assertEqual(identity.json(), self.customer)
        self.assertNotIn('password', identity.text)

    async def test_missing_and_fabricated_tokens_rejected(self):
        for token in (None, 'x'*43):
            self.assertEqual((await self.request('GET','/api/auth/me',token)).status_code,401)

    async def test_customer_cannot_access_staff_route_even_with_spoofed_headers(self):
        response = await self.request('GET','/api/staff/access-check',self.token(),
            headers={'X-Role':'staff','X-User-ID': self.staff['user_id']})
        self.assertEqual(response.status_code,403)

    async def test_staff_can_access_staff_route(self):
        response = await self.request('GET','/api/staff/access-check',self.token('staff1'))
        self.assertEqual(response.status_code,200)
        self.assertEqual(response.json()['user_id'],self.staff['user_id'])

    async def test_login_cannot_supply_role_or_customer_id(self):
        response = await self.request('POST','/api/auth/login',json={
            'username':'customer1','password':PASSWORD,'role':'staff','customer_id':'CUST-002'})
        self.assertEqual(response.status_code,422)
        self.assertNotIn(PASSWORD,response.text)
        self.assertEqual(self.sql('SELECT COUNT(*) FROM auth_sessions')[0][0],0)

    async def test_bad_password_and_unknown_user_have_same_error(self):
        responses = [await self.request('POST','/api/auth/login',json={
            'username':name,'password':'wrong'}) for name in ('customer1','unknown')]
        self.assertEqual(responses[0].status_code,401)
        self.assertEqual(responses[0].json(),responses[1].json())
        self.assertEqual(self.sql('SELECT COUNT(*) FROM auth_sessions')[0][0],0)

    async def test_logout_invalidates_token(self):
        token = self.token()
        self.assertEqual((await self.request('POST','/api/auth/logout',token)).status_code,200)
        self.assertEqual((await self.request('GET','/api/auth/me',token)).status_code,401)

    async def test_expired_token_is_rejected(self):
        token = self.token()
        self.sql('UPDATE auth_sessions SET expires_at=0')
        self.assertEqual((await self.request('GET','/api/auth/me',token)).status_code,401)

    async def test_disabling_account_invalidates_existing_access(self):
        token = self.token()
        self.sql('UPDATE auth_users SET active=0 WHERE username=?',('customer1',))
        self.assertEqual((await self.request('GET','/api/auth/me',token)).status_code,401)
        result=await self.request('POST','/api/auth/login',json={'username':'customer1','password':PASSWORD})
        self.assertEqual(result.status_code,401)

    async def test_role_is_reloaded_for_existing_session(self):
        token = self.token('staff1')
        self.sql("UPDATE auth_users SET role='customer',customer_id='CUST-001' WHERE username='staff1'")
        self.assertEqual((await self.request('GET','/api/staff/access-check',token)).status_code,403)

    async def test_failed_login_limit_and_expiry(self):
        for _ in range(5):
            response=await self.request('POST','/api/auth/login',json={'username':'customer1','password':'wrong'})
            self.assertEqual(response.status_code,401)
        response=await self.request('POST','/api/auth/login',json={'username':'customer1','password':PASSWORD})
        self.assertEqual(response.status_code,429)
        self.sql('UPDATE auth_login_limits SET reset_at=0')
        response=await self.request('POST','/api/auth/login',json={'username':'customer1','password':PASSWORD})
        self.assertEqual(response.status_code,200)

    async def test_auth_unavailable_does_not_affect_liveness(self):
        with patch('database.DEFAULT_DB_PATH', Path(self.temp.name)/'missing.sqlite3'):
            response=await self.request('POST','/api/auth/login',json={'username':'customer1','password':PASSWORD})
            self.assertEqual(response.status_code,503)
            self.assertEqual((await self.request('GET','/api/health/live')).status_code,200)

    async def test_password_and_token_are_not_stored_verbatim(self):
        token=self.token()
        stored=self.sql("SELECT password_hash FROM auth_users WHERE username='customer1'")[0][0]
        self.assertTrue(stored.startswith('$argon2id$'))
        self.assertTrue(PASSWORD_HASHER.verify(stored,PASSWORD))
        digest=self.sql('SELECT token_hash FROM auth_sessions')[0][0]
        self.assertEqual(digest,hashlib.sha256(token.encode()).hexdigest())
        self.assertNotEqual(digest,token)

    async def test_init_rerun_preserves_orders_accounts_and_sessions(self):
        token=self.token()
        before=self.sql('SELECT * FROM orders')
        passwords=self.sql('SELECT * FROM auth_users')
        backup=initialize_auth(self.db)
        self.assertTrue(Path(backup).exists())
        self.assertEqual(self.sql('SELECT * FROM orders'),before)
        self.assertEqual(self.sql('SELECT * FROM auth_users'),passwords)
        self.assertEqual(resolve_session(token,self.db),self.customer)

    async def test_duplicate_account_does_not_overwrite_role_or_password(self):
        with self.assertRaises(ValueError):
            create_account('CUSTOMER1','different long password','staff',db_path=self.db)
        self.assertEqual(resolve_session(self.token(),self.db),self.customer)

    async def test_customer_link_must_exist(self):
        with self.assertRaises(ValueError):
            create_account('customer9',PASSWORD,'customer','CUST-999',self.db)
        self.assertEqual(self.sql('SELECT COUNT(*) FROM auth_users')[0][0],2)

    async def test_validation_response_never_echoes_password(self):
        secret='sensitive-password-'*10
        response=await self.request('POST','/api/auth/login',json={'username':'customer1','password':secret})
        self.assertEqual(response.status_code,422)
        self.assertNotIn(secret,response.text)

    async def test_new_login_issues_distinct_tokens(self):
        first,second=self.token(),self.token()
        self.assertNotEqual(first,second)
        self.assertEqual(resolve_session(first,self.db),resolve_session(second,self.db))


if __name__=='__main__':
    unittest.main()
