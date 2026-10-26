"""Add one fictional order without resetting any existing order or approval."""
import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from uuid import uuid4
from database import connect_existing


def add_demo_order(db_path=None, *, backup=True):
    with closing(connect_existing(db_path)) as conn:
        backup_path = None
        if backup:
            from pathlib import Path
            path = Path(conn.execute('PRAGMA database_list').fetchone()['file'])
            folder = path.parent / 'backups'
            folder.mkdir(exist_ok=True)
            stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
            backup_path = folder / f'{path.stem}-before-demo-order-{stamp}-{uuid4().hex[:8]}.sqlite3'
            with closing(sqlite3.connect(backup_path)) as destination:
                conn.backup(destination)
        with conn:
            conn.execute('BEGIN IMMEDIATE')
            existing = conn.execute("SELECT * FROM orders WHERE order_id='RD-1005'").fetchone()
            if existing:
                items = conn.execute("SELECT * FROM order_items WHERE order_id='RD-1005'").fetchall()
                if existing['customer_id'] != 'CUST-001' or existing['total_pence'] != 3500 or existing['currency'] != 'GBP' or len(items) != 1 or tuple(items[0][k] for k in ('product_id','quantity','unit_price_pence')) != ('PRD-001',1,3500):
                    raise ValueError('RD-1005 is already used by different data; nothing was changed.')
                return {'created': False, 'order_id': 'RD-1005', 'reason': 'existing_order_preserved', 'backup': str(backup_path) if backup_path else None}
            if not conn.execute("SELECT 1 FROM products WHERE product_id='PRD-001'").fetchone():
                raise ValueError('Import the existing catalogue first.')
            conn.execute("""INSERT INTO orders (order_id,customer_id,order_status,delivery_status,delivery_note,estimated_delivery_date,currency,total_pence,refunded_pence,snapshot_date) VALUES
                ('RD-1005','CUST-001','processing','not_dispatched',
                 'The warehouse is preparing this demo order.',NULL,'GBP',3500,0,'2026-10-26')""")
            conn.execute("""INSERT INTO order_items
                (order_id,line_number,product_id,product_name,quantity,unit_price_pence)
                VALUES ('RD-1005',1,'PRD-001','Everyday Laptop Stand',1,3500)""")
        return {'created': True, 'order_id': 'RD-1005', 'amount_pence': 3500,
                'backup': str(backup_path) if backup_path else None}


if __name__ == '__main__':
    print(json.dumps(add_demo_order(), indent=2))
