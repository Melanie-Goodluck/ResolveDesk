"""Import demo seeds without overwriting existing orders or approval history."""
import json
import re
import sqlite3
from contextlib import closing
from datetime import date, datetime, timezone
from pathlib import Path
from uuid import uuid4

from database import DEFAULT_DB_PATH

SEED_PATH = Path(__file__).resolve().parent / 'data' / 'orders.json'
FIELDS = ('order_id', 'customer_id', 'order_status', 'delivery_status',
          'delivery_note', 'estimated_delivery_date', 'currency',
          'total_pence', 'refunded_pence')


def load_seed(seed_path):
    rows = json.loads(Path(seed_path).read_text(encoding='utf-8-sig'))
    if not isinstance(rows, list) or not rows:
        raise ValueError('Seed must be a nonempty list of orders.')
    seen = set()
    for row in rows:
        if not isinstance(row, dict) or set(row) != set(FIELDS):
            raise ValueError('Each seed order must contain exactly the expected fields.')
        for field in FIELDS:
            if field not in ('total_pence', 'refunded_pence', 'estimated_delivery_date'):
                if not isinstance(row[field], str) or not row[field].strip():
                    raise ValueError(f'Invalid {field}.')
        if not re.fullmatch(r'RD-[0-9]{4}', row['order_id']):
            raise ValueError('Invalid demo order ID.')
        if row['order_id'] in seen:
            raise ValueError('Duplicate seed order ID.')
        seen.add(row['order_id'])
        if row['currency'] != 'GBP':
            raise ValueError('This demo seed supports GBP only.')
        total, refunded = row['total_pence'], row['refunded_pence']
        if type(total) is not int or type(refunded) is not int or not 0 <= refunded <= total or total <= 0:
            raise ValueError('Invalid seed money amounts.')
        if row['estimated_delivery_date'] is not None:
            date.fromisoformat(row['estimated_delivery_date'])
    return rows


def migrate_orders(db_path=DEFAULT_DB_PATH, seed_path=SEED_PATH, *, backup=True):
    rows = load_seed(seed_path)
    path = Path(db_path).resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    backup_path = None
    if backup and path.exists():
        folder = path.parent / 'backups'
        folder.mkdir(exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
        backup_path = folder / f'{path.stem}-before-orders-{stamp}-{uuid4().hex[:8]}.sqlite3'
        with closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)) as src:
            with closing(sqlite3.connect(backup_path)) as dst:
                src.backup(dst)

    with closing(sqlite3.connect(path, timeout=10)) as connection:
        with connection:
            connection.execute('BEGIN IMMEDIATE')
            connection.execute('''CREATE TABLE IF NOT EXISTS orders (
                order_id TEXT PRIMARY KEY,
                customer_id TEXT NOT NULL,
                order_status TEXT NOT NULL,
                delivery_status TEXT NOT NULL,
                delivery_note TEXT NOT NULL,
                estimated_delivery_date TEXT,
                currency TEXT NOT NULL,
                total_pence INTEGER NOT NULL CHECK(typeof(total_pence) = 'integer' AND total_pence > 0),
                refunded_pence INTEGER NOT NULL CHECK(typeof(refunded_pence) = 'integer' AND refunded_pence >= 0 AND refunded_pence <= total_pence),
                snapshot_date TEXT NOT NULL
            )''')
            inserted = 0
            for row in rows:
                cursor = connection.execute('''INSERT INTO orders (
                    order_id, customer_id, order_status, delivery_status, delivery_note,
                    estimated_delivery_date, currency, total_pence, refunded_pence, snapshot_date
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(order_id) DO NOTHING''',
                    tuple(row[field] for field in FIELDS) + ('2026-10-24',))
                inserted += cursor.rowcount
            has_proposals = connection.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='refund_proposals'").fetchone()
            if has_proposals:
                orphan = connection.execute('''SELECT p.proposal_id FROM refund_proposals p
                    LEFT JOIN orders o ON o.order_id = p.order_id AND o.customer_id = p.customer_id
                    WHERE o.order_id IS NULL LIMIT 1''').fetchone()
                if orphan:
                    raise ValueError('An existing proposal has no matching order/owner. Migration rolled back.')
            total = connection.execute('SELECT COUNT(*) FROM orders').fetchone()[0]
    return {'inserted': inserted, 'existing_seed_rows_kept': len(rows) - inserted,
            'total_orders': total, 'backup': str(backup_path) if backup_path else None}


if __name__ == '__main__':
    print(json.dumps(migrate_orders(), indent=2))
