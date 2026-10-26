"""Local demo account and session store; no public registration."""
import hashlib
import re
import secrets
import sqlite3
import time
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from database import connect_existing

PASSWORD_HASHER = PasswordHasher(time_cost=2, memory_cost=19456, parallelism=1)
DUMMY_HASH = PASSWORD_HASHER.hash(secrets.token_urlsafe(32))
SESSION_SECONDS = 3600
MAX_FAILURES = 5
LOCK_SECONDS = 60


class AuthUnavailable(RuntimeError):
    pass


class InvalidCredentials(ValueError):
    pass


class LoginLimited(ValueError):
    pass


def initialize_auth(db_path=None):
    """Add auth tables and back up the existing database; never reset records."""
    with closing(connect_existing(db_path)) as conn:
        path = Path(conn.execute('PRAGMA database_list').fetchone()[2])
        folder = path.parent / 'backups'
        folder.mkdir(exist_ok=True)
        backup = folder / f'resolvedesk-before-auth-{uuid4().hex}.sqlite3'
        with closing(sqlite3.connect(backup)) as destination:
            conn.backup(destination)
        try:
            conn.execute('BEGIN IMMEDIATE')
            conn.execute('''CREATE TABLE IF NOT EXISTS auth_users (
                user_id TEXT PRIMARY KEY, username TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL, role TEXT NOT NULL CHECK(role IN ('customer','staff')),
                customer_id TEXT, active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1)),
                created_at TEXT NOT NULL,
                CHECK((role='customer' AND customer_id IS NOT NULL) OR
                      (role='staff' AND customer_id IS NULL)))''')
            conn.execute('''CREATE TABLE IF NOT EXISTS auth_sessions (
                token_hash TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES auth_users(user_id),
                created_at REAL NOT NULL, expires_at REAL NOT NULL)''')
            conn.execute('''CREATE TABLE IF NOT EXISTS auth_login_limits (
                username TEXT PRIMARY KEY, failures INTEGER NOT NULL, reset_at REAL NOT NULL)''')
            conn.commit()
        except Exception:
            conn.rollback()
            raise
    return str(backup)


def _ready(conn):
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if not {'auth_users', 'auth_sessions', 'auth_login_limits'} <= tables:
        raise AuthUnavailable('Run python manage_accounts.py init first.')


def _username(value):
    if not isinstance(value, str):
        raise ValueError('Username must be text.')
    value = value.strip().lower()
    if not re.fullmatch(r'[a-z0-9][a-z0-9_.-]{2,63}', value):
        raise ValueError('Username must contain 3–64 letters, digits, dots, underscores or hyphens.')
    return value


def _public(row):
    return {k: row[k] for k in ('user_id', 'username', 'role', 'customer_id')}


def create_account(username, password, role, customer_id=None, db_path=None):
    username = _username(username)
    if not isinstance(password, str) or not 15 <= len(password) <= 128:
        raise ValueError('Use a password between 15 and 128 characters.')
    if role not in ('customer', 'staff'):
        raise ValueError('Choose customer or staff.')
    if role == 'staff' and customer_id is not None:
        raise ValueError('Staff accounts must not have a customer ID.')
    with closing(connect_existing(db_path)) as conn:
        _ready(conn)
        try:
            conn.execute('BEGIN IMMEDIATE')
            if role == 'customer' and not conn.execute(
                'SELECT 1 FROM orders WHERE customer_id=?', (customer_id,)).fetchone():
                raise ValueError('Customer ID must match an existing demo customer.')
            if conn.execute('SELECT 1 FROM auth_users WHERE username=?', (username,)).fetchone():
                raise ValueError('Username already exists. No account was changed.')
            user_id = str(uuid4())
            conn.execute('INSERT INTO auth_users VALUES (?,?,?,?,?,1,?)',
                (user_id, username, PASSWORD_HASHER.hash(password), role, customer_id,
                 datetime.now(timezone.utc).isoformat()))
            row = conn.execute('SELECT * FROM auth_users WHERE user_id=?', (user_id,)).fetchone()
            conn.commit()
            return _public(row)
        except Exception:
            conn.rollback()
            raise


def login(username, password, db_path=None):
    try:
        username = _username(username)
    except ValueError:
        raise InvalidCredentials('Invalid username or password.') from None
    if not isinstance(password, str) or not 1 <= len(password) <= 128:
        raise InvalidCredentials('Invalid username or password.')
    with closing(connect_existing(db_path)) as conn:
        _ready(conn)
        try:
            conn.execute('BEGIN IMMEDIATE')
            now = time.time()
            conn.execute('DELETE FROM auth_login_limits WHERE reset_at<=?', (now,))
            limit = conn.execute('SELECT * FROM auth_login_limits WHERE username=?', (username,)).fetchone()
            if limit and limit['failures'] >= MAX_FAILURES:
                raise LoginLimited('Too many attempts. Try again in one minute.')
            row = conn.execute('SELECT * FROM auth_users WHERE username=?', (username,)).fetchone()
            try:
                valid = PASSWORD_HASHER.verify(row['password_hash'] if row else DUMMY_HASH, password)
            except (VerificationError, InvalidHashError):
                valid = False
            if not valid or row is None or not row['active']:
                conn.execute('''INSERT INTO auth_login_limits VALUES (?,1,?)
                    ON CONFLICT(username) DO UPDATE SET failures=failures+1''',
                    (username, now + LOCK_SECONDS))
                conn.commit()
                raise InvalidCredentials('Invalid username or password.')
            conn.execute('DELETE FROM auth_login_limits WHERE username=?', (username,))
            conn.execute('DELETE FROM auth_sessions WHERE expires_at<=?', (now,))
            token = secrets.token_urlsafe(32)
            expires = time.time() + SESSION_SECONDS
            conn.execute('INSERT INTO auth_sessions VALUES (?,?,?,?)',
                         (_token_hash(token), row['user_id'], now, expires))
            conn.commit()
            return {'access_token': token, 'token_type': 'bearer',
                    'expires_in': SESSION_SECONDS, 'user': _public(row)}
        except Exception:
            conn.rollback()
            raise


def _token_hash(token):
    return hashlib.sha256(token.encode('utf-8')).hexdigest()


def resolve_session(token, db_path=None):
    if not isinstance(token, str) or not re.fullmatch(r'[A-Za-z0-9_-]{43}', token):
        return None
    with closing(connect_existing(db_path, readonly=True)) as conn:
        _ready(conn)
        row = conn.execute('''SELECT u.* FROM auth_users u JOIN auth_sessions s
            ON u.user_id=s.user_id WHERE s.token_hash=? AND s.expires_at>? AND u.active=1''',
            (_token_hash(token), time.time())).fetchone()
        return _public(row) if row else None


def logout(token, db_path=None):
    with closing(connect_existing(db_path)) as conn:
        _ready(conn)
        conn.execute('DELETE FROM auth_sessions WHERE token_hash=?', (_token_hash(token),))
        conn.commit()
