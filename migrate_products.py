"""Add demo products and historical order items without rewriting order history."""
import json
import re
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4
from database import connect_existing, DEFAULT_DB_PATH

SEED_PATH = Path(__file__).resolve().parent / 'data' / 'catalogue.json'


def load_catalogue(path):
    data = json.loads(Path(path).read_text(encoding='utf-8-sig'))
    if not isinstance(data, dict) or set(data) != {'products', 'orders'}:
        raise ValueError('Expected products and orders lists.')
    for key in ('products', 'orders'):
        if not isinstance(data[key], list) or not data[key]:
            raise ValueError('Products and orders must be nonempty lists.')
    products = {}
    for p in data['products']:
        if not isinstance(p, dict) or set(p) != {'product_id','name','description','category','currency','price_pence'}:
            raise ValueError('Invalid product fields.')
        if any(not isinstance(p[k], str) or not p[k].strip() for k in p if k != 'price_pence'):
            raise ValueError('Invalid product text.')
        if not re.fullmatch(r'PRD-[0-9]{3}', p['product_id']) or p['product_id'] in products:
            raise ValueError('Invalid or duplicate product ID.')
        if p['currency'] != 'GBP' or type(p['price_pence']) is not int or p['price_pence'] <= 0:
            raise ValueError('Invalid product price or currency.')
        products[p['product_id']] = p
    seen = set()
    for order in data['orders']:
        if not isinstance(order, dict) or set(order) != {'order_id','customer_id','items'}:
            raise ValueError('Invalid order fields.')
        if not isinstance(order['order_id'], str) or not re.fullmatch(r'RD-[0-9]{4}', order['order_id']) or order['order_id'] in seen:
            raise ValueError('Invalid or duplicate order ID.')
        if not isinstance(order['customer_id'], str) or not order['customer_id'].strip():
            raise ValueError('Invalid customer ID.')
        seen.add(order['order_id'])
        if not isinstance(order['items'], list) or not order['items']:
            raise ValueError('Order items must be nonempty.')
        for item in order['items']:
            if not isinstance(item, dict) or set(item) != {'product_id','product_name','quantity','unit_price_pence'}:
                raise ValueError('Invalid item fields.')
            if not isinstance(item['product_id'],str) or item['product_id'] not in products:
                raise ValueError('Unknown product.')
            if not isinstance(item['product_name'],str) or not item['product_name'].strip():
                raise ValueError('Invalid historical name.')
            if any(type(item[k]) is not int or item[k] <= 0 for k in ('quantity','unit_price_pence')):
                raise ValueError('Invalid item quantity or price.')
    return data


def migrate_products(db_path=None, seed_path=SEED_PATH, *, backup=True):
    data = load_catalogue(seed_path)
    path = Path(db_path if db_path is not None else DEFAULT_DB_PATH).resolve()
    backup_path = None
    with closing(connect_existing(path)) as conn:
        if backup:
            folder = path.parent / 'backups'
            folder.mkdir(exist_ok=True)
            stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
            backup_path = folder / f'{path.stem}-before-products-{stamp}-{uuid4().hex[:8]}.sqlite3'
            with closing(sqlite3.connect(backup_path)) as dst:
                conn.backup(dst)
        with conn:
            conn.execute('BEGIN IMMEDIATE')
            conn.execute('''CREATE TABLE IF NOT EXISTS products (
                product_id TEXT PRIMARY KEY, name TEXT NOT NULL, description TEXT NOT NULL,
                category TEXT NOT NULL, currency TEXT NOT NULL CHECK(currency='GBP'),
                price_pence INTEGER NOT NULL CHECK(typeof(price_pence)='integer' AND price_pence>0))''')
            conn.execute('''CREATE TABLE IF NOT EXISTS order_items (
                order_id TEXT NOT NULL REFERENCES orders(order_id),
                line_number INTEGER NOT NULL CHECK(line_number>0),
                product_id TEXT NOT NULL REFERENCES products(product_id),
                product_name TEXT NOT NULL,
                quantity INTEGER NOT NULL CHECK(typeof(quantity)='integer' AND quantity>0),
                unit_price_pence INTEGER NOT NULL CHECK(typeof(unit_price_pence)='integer' AND unit_price_pence>0),
                PRIMARY KEY(order_id,line_number))''')
            inserted_products = inserted_items = 0
            for p in data['products']:
                inserted_products += conn.execute('''INSERT INTO products
                    (product_id,name,description,category,currency,price_pence) VALUES (?,?,?,?,?,?)
                    ON CONFLICT(product_id) DO NOTHING''', tuple(p[k] for k in
                    ('product_id','name','description','category','currency','price_pence'))).rowcount
            for o in data['orders']:
                saved = conn.execute('SELECT * FROM orders WHERE order_id=? AND customer_id=?',
                                     (o['order_id'],o['customer_id'])).fetchone()
                if saved is None or saved['currency'] != 'GBP':
                    raise ValueError('Seed order/owner/currency does not match. Migration rolled back.')
                existing = conn.execute('SELECT * FROM order_items WHERE order_id=? ORDER BY line_number', (o['order_id'],)).fetchall()
                items = existing if existing else o['items']
                if sum(i['quantity'] * i['unit_price_pence'] for i in items) != saved['total_pence']:
                    raise ValueError('Item total does not match saved order. Migration rolled back.')
                # Existing historical items are never replaced or supplemented by a seed rerun.
                if not existing:
                    for n,item in enumerate(items,1):
                        conn.execute('''INSERT INTO order_items
                            (order_id,line_number,product_id,product_name,quantity,unit_price_pence)
                            VALUES (?,?,?,?,?,?)''', (o['order_id'],n,item['product_id'],
                            item['product_name'],item['quantity'],item['unit_price_pence']))
                        inserted_items += 1
            counts = {table: conn.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0]
                      for table in ('products','order_items')}
    return {'inserted_products':inserted_products,'inserted_order_items':inserted_items,
            'total_products':counts['products'],'total_order_items':counts['order_items'],
            'backup': str(backup_path) if backup_path else None}


if __name__ == '__main__':
    print(json.dumps(migrate_products(),indent=2))
