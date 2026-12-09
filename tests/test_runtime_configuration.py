"""Isolation checks for externally configured database/model locations."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace

import support_service

ROOT = Path(__file__).resolve().parents[1]


class RuntimeConfigurationTests(unittest.TestCase):
    def test_external_database_survives_fresh_process_and_reinitialization(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / 'volume' / 'demo.sqlite3'
            env = dict(os.environ, RESOLVEDESK_DB_PATH=str(target))
            script = '''
from migrate_orders import migrate_orders
from migrate_products import migrate_products
from auth_store import initialize_auth, create_account
migrate_orders()
migrate_products()
initialize_auth()
create_account('dockercheck', 'Temporary-test-password-123!', 'customer', 'CUST-001')
'''
            subprocess.run([sys.executable, '-c', script], cwd=ROOT, env=env, check=True, capture_output=True)
            # New process: same migrations must preserve the account and modified order.
            subprocess.run([sys.executable, '-c', '''
from database import connect_existing
from migrate_orders import migrate_orders
from migrate_products import migrate_products
from auth_store import initialize_auth, login
with connect_existing() as c:
    c.execute("UPDATE orders SET delivery_note='persistent marker' WHERE order_id='RD-1001'")
migrate_orders()
migrate_products()
initialize_auth()
assert login('dockercheck', 'Temporary-test-password-123!')['access_token']
with connect_existing() as c:
    assert c.execute('SELECT COUNT(*) FROM products').fetchone()[0] == 12
    assert c.execute("SELECT delivery_note FROM orders WHERE order_id='RD-1001'").fetchone()[0] == 'persistent marker'
'''], cwd=ROOT, env=env, check=True, capture_output=True)
            self.assertTrue(target.is_file())

    def test_disposable_verifier_does_not_touch_database_override(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / 'sentinel.sqlite3'
            original = b'Live database sentinel: must not be opened or modified.'
            target.write_bytes(original)
            env = dict(os.environ, RESOLVEDESK_DB_PATH=str(target))
            subprocess.run([sys.executable, 'verify_setup.py'], cwd=ROOT, env=env,
                           check=True, capture_output=True)
            self.assertEqual(target.read_bytes(), original)

    def test_model_url_override_and_native_default(self):
        response = SimpleNamespace(done_reason='stop', message=SimpleNamespace(tool_calls=[
            SimpleNamespace(function=SimpleNamespace(name='unsupported_request', arguments={'order_id': 'RD-1001'}))]))
        for setting, expected in (('', 'http://localhost:11434'), ('http://host.docker.internal:11434', 'http://host.docker.internal:11434')):
            with self.subTest(setting=setting), patch.dict(os.environ, {'RESOLVEDESK_OLLAMA_URL': setting}), patch.object(support_service, 'Client') as client:
                client.return_value.chat.return_value = response
                answer = support_service.investigate_support('Write a poem about RD-1001', 'CUST-001')
                client.assert_called_once_with(host=expected, timeout=120, trust_env=False)
                self.assertEqual(answer['actions_performed'], [])
