"""Read catalogue data and customer-owned historical order items."""
from contextlib import closing
from database import connect_existing
from order_tools import get_order


def list_products(db_path=None):
    with closing(connect_existing(db_path,readonly=True)) as conn:
        return {'products':[dict(r) for r in conn.execute(
            'SELECT product_id,name,description,category,currency,price_pence FROM products ORDER BY product_id')]}


def get_order_items(order_id,customer_id,db_path=None):
    with closing(connect_existing(db_path,readonly=True)) as conn:
        conn.execute('BEGIN')
        owned = get_order(order_id,customer_id,connection=conn)
        if not owned['ok']:
            return owned
        oid = owned['order']['order_id']
        rows = conn.execute('''SELECT line_number,product_id,product_name,quantity,unit_price_pence
            FROM order_items WHERE order_id=? ORDER BY line_number''',(oid,)).fetchall()
        if not rows:
            raise RuntimeError('Order items unavailable. Run migrate_products.py.')
        items = [dict(row) | {'line_total_pence':row['quantity']*row['unit_price_pence']} for row in rows]
        total = sum(i['line_total_pence'] for i in items)
        if total != owned['order']['total_pence']:
            raise RuntimeError('Order item totals do not match.')
        return {'order_id':oid,'currency':owned['order']['currency'],'items':items,'total_pence':total,'ok':True}


def get_product(product_id, db_path=None):
    """Current database price/name plus local editorial demo content."""
    import json
    from pathlib import Path
    with closing(connect_existing(db_path, readonly=True)) as conn:
        row = conn.execute('SELECT product_id,name,description,category,currency,price_pence FROM products WHERE product_id=?', (product_id,)).fetchone()
    if row is None:
        return None
    details = json.loads((Path(__file__).resolve().parent / 'data/product_details.json').read_text(encoding='utf-8'))
    return {'product': dict(row), 'details': details.get(product_id, {'overview': row['description'], 'features': [], 'specifications': {}})}
