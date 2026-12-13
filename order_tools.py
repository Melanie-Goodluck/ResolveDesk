from contextlib import closing

from database import connect_existing


def get_order(order_id: str, customer_id: str, db_path=None, *, connection=None) -> dict:
    """Read an owned order from SQLite, optionally in the caller's transaction."""
    if not isinstance(order_id, str) or not order_id.strip():
        return {'ok': False, 'error': 'invalid_order_id'}
    if not isinstance(customer_id, str) or not customer_id.strip():
        return {'ok': False, 'error': 'invalid_customer_id'}
    if connection is None:
        with closing(connect_existing(db_path, readonly=True)) as conn:
            return get_order(order_id, customer_id, connection=conn)
    row = connection.execute(
        'SELECT * FROM orders WHERE order_id = ? AND customer_id = ?',
        (order_id.strip().upper(), customer_id.strip()),
    ).fetchone()
    if row is None:
        return {'ok': False, 'error': 'order_not_found',
                'message': 'No matching order was found for this customer.'}
    order = dict(row)
    snapshot = order.pop('snapshot_date')
    order.pop('customer_id')
    return {'ok': True, 'snapshot_date': snapshot, 'order': order}


def list_customer_orders(customer_id: str, db_path=None, *, limit=20, offset=0, newest=False) -> dict:
    """Return one bounded page of owned orders, with a consistent total count."""
    if not isinstance(customer_id, str) or not customer_id.strip():
        raise ValueError('Customer identity required.')
    if type(limit) is not int or not 1 <= limit <= 100:
        raise ValueError('Limit must be between 1 and 100.')
    if type(offset) is not int or offset < 0:
        raise ValueError('Offset must be nonnegative.')
    with closing(connect_existing(db_path, readonly=True)) as connection:
        connection.execute('BEGIN')
        total = connection.execute('SELECT COUNT(*) FROM orders WHERE customer_id=?',
                                   (customer_id.strip(),)).fetchone()[0]
        rows = connection.execute('''SELECT order_id,order_status,delivery_status,
            delivery_note,estimated_delivery_date,currency,total_pence,refunded_pence
            FROM orders WHERE customer_id=? ORDER BY CASE WHEN ? THEN rowid END DESC, order_id ASC LIMIT ? OFFSET ?''',
            (customer_id.strip(), newest, limit, offset)).fetchall()
        products = {row['order_id']: [] for row in rows}
        if rows and connection.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='order_items'").fetchone():
            placeholders = ','.join('?' for _ in rows)
            for oid, name, qty in connection.execute(
                    f'SELECT order_id,product_name,quantity FROM order_items WHERE order_id IN ({placeholders}) ORDER BY line_number',
                    tuple(products)):
                products[oid].append(name if qty == 1 else f'{name} × {qty}')
        return {'orders': [dict(row, products=products[row['order_id']]) for row in rows], 'total': total,
                'limit': limit, 'offset': offset, 'has_more': offset + len(rows) < total}
