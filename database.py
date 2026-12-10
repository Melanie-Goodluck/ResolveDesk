"""Shared SQLite location; runtime code never silently seeds orders."""
from pathlib import Path
import sqlite3
import os
from contextvars import ContextVar

REQUEST_DB_PATH = ContextVar("resolvedesk_request_db", default=None)

DEFAULT_DB_PATH = Path(os.environ.get('RESOLVEDESK_DB_PATH') or
                       Path(__file__).resolve().parent / 'data' / 'resolvedesk.sqlite3')


def resolve_path(db_path=None):
    return Path(db_path if db_path is not None else (REQUEST_DB_PATH.get() or DEFAULT_DB_PATH)).resolve()


def connect_existing(db_path=None, *, readonly=False):
    path = resolve_path(db_path)
    if not path.exists():
        raise RuntimeError('Database missing. Run python migrate_orders.py first.')
    connection = sqlite3.connect(
        path.as_uri() + ('?mode=ro' if readonly else '?mode=rw'),
        uri=True, timeout=10,
    )
    connection.row_factory = sqlite3.Row
    connection.execute('PRAGMA foreign_keys = ON')
    return connection
