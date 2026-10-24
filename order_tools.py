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
