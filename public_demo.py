"""Bounded, disposable visitor workspaces for the public portfolio deployment.

One process only. Never opens the operator's normal database.
"""
import hashlib
import secrets
import shutil
import tempfile
import threading
import time
from contextlib import closing
from pathlib import Path

import auth_store
from migrate_orders import migrate_orders
from migrate_products import migrate_products
from database import connect_existing


class DemoLimit(Exception):
    pass


class DemoExpired(Exception):
    pass


class DemoStore:
    def __init__(self, *, capacity=60, ttl=3600):
        self.root = Path(tempfile.mkdtemp(prefix='resolvedesk-public-'))
        self.template = self.root / 'template.sqlite3'
        self.capacity, self.ttl = capacity, ttl
        self.lock = threading.RLock()
        self.workspaces = {}
        self.starts = []
        self.ai_calls = []
        migrate_orders(self.template, backup=False)
        migrate_products(self.template, backup=False)
        auth_store.initialize_auth(self.template)
        for username, role, customer in [('visitor', 'customer', 'CUST-001'), ('reviewer', 'staff', None)]:
            auth_store.create_account(username, secrets.token_urlsafe(32), role, customer, self.template)
        shutil.rmtree(self.root / 'backups', ignore_errors=True)

    @staticmethod
    def key(token):
        if not isinstance(token, str) or len(token) != 43:
            raise DemoExpired()
        return hashlib.sha256(token.encode()).hexdigest()

    def prune(self):
        now = time.monotonic()
        for key, item in list(self.workspaces.items()):
            if item['expires'] <= now and item['active'] == 0:
                item['path'].unlink(missing_ok=True)
                del self.workspaces[key]

    def create(self):
        with self.lock:
            self.prune()
            now = time.monotonic()
            self.starts = [t for t in self.starts if now-t < 60]
            if len(self.starts) >= 12 or len(self.workspaces) >= self.capacity:
                raise DemoLimit()
            token = secrets.token_urlsafe(32)
            key = self.key(token)
            path = self.root / (key + '.sqlite3')
            shutil.copyfile(self.template, path)
            self.workspaces[key] = dict(path=path, expires=now+self.ttl, active=0, calls=[], requests=[])
            self.starts.append(now)
            return token

    def acquire(self, token):
        with self.lock:
            self.prune()
            item = self.workspaces.get(self.key(token))
            if not item or item['expires'] <= time.monotonic():
                raise DemoExpired()
            now = time.monotonic()
            item['requests'] = [t for t in item['requests'] if now-t < 60]
            if len(item['requests']) >= 120:
                raise DemoLimit()
            item['requests'].append(now)
            item['active'] += 1
            return item['path']

    def release(self, token):
        with self.lock:
            item = self.workspaces.get(self.key(token))
            if item:
                item['active'] -= 1
            self.prune()

    def allow_ai(self, token):
        with self.lock:
            item = self.workspaces.get(self.key(token))
            if not item or item['expires'] <= time.monotonic():
                raise DemoExpired()
            now = time.monotonic()
            self.ai_calls = [t for t in self.ai_calls if now-t < 86400]
            recent = [t for t in self.ai_calls if now-t < 60]
            # Global budget plus per-workspace budget, shared by every public visitor.
            if len(self.ai_calls) >= 100 or len(recent) >= 3 or len(item['calls']) >= 8:
                raise DemoLimit()
            self.ai_calls.append(now)
            item['calls'].append(now)

    def role_session(self, path, role):
        if role not in ('customer', 'staff'):
            raise ValueError('Unknown demo role')
        with closing(connect_existing(path)) as conn:
            row = conn.execute('SELECT * FROM auth_users WHERE role=?', (role,)).fetchone()
            token = secrets.token_urlsafe(32)
            now = time.time()
            # Switching roles revokes this workspace's prior bearer sessions.
            conn.execute('DELETE FROM auth_sessions')
            conn.execute('INSERT INTO auth_sessions VALUES (?,?,?,?)',
                         (auth_store._token_hash(token), row['user_id'], now, now+self.ttl))
            conn.commit()
            return dict(access_token=token, token_type='bearer', expires_in=self.ttl,
                        user=auth_store._public(row))

    def close(self):
        shutil.rmtree(self.root, ignore_errors=True)
