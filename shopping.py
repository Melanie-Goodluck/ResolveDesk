"""Simulated checkout and customer-scoped product references."""
from contextlib import closing
from datetime import date
import re
from uuid import UUID

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field

from database import connect_existing
from support_service import result


class Item(BaseModel):
    model_config = ConfigDict(extra='forbid')
    product_id: str = Field(pattern=r'^PRD-[0-9]{3}$')
    quantity: int = Field(strict=True, ge=1, le=10)


class Checkout(BaseModel):
    model_config = ConfigDict(extra='forbid')
    items: list[Item] = Field(min_length=1, max_length=12)
    total_pence: int = Field(strict=True, gt=0)
    request_id: UUID
    confirmed: bool = Field(strict=True)


def place_order(body, customer, db_path=None):
    ids = [item.product_id for item in body.items]
    if not body.confirmed or len(set(ids)) != len(ids):
        raise HTTPException(422, 'Review your cart and confirm the order.')
    key = (customer, str(body.request_id))
    signature = body.model_dump_json()
    with closing(connect_existing(db_path)) as db, db:
        db.execute('BEGIN IMMEDIATE')
        db.execute('''CREATE TABLE IF NOT EXISTS demo_checkouts (
            customer_id TEXT NOT NULL, request_id TEXT NOT NULL, cart TEXT NOT NULL,
            order_id TEXT UNIQUE NOT NULL REFERENCES orders(order_id),
            PRIMARY KEY(customer_id,request_id))''')
        previous = db.execute('SELECT * FROM demo_checkouts WHERE customer_id=? AND request_id=?', key).fetchone()
        if previous:
            if previous['cart'] != signature:
                raise HTTPException(409, 'This checkout was already used. Check My orders.')
            return {'order_id': previous['order_id']}
        lines = []
        for item in body.items:
            product = db.execute('SELECT name,price_pence FROM products WHERE product_id=?',
                                 (item.product_id,)).fetchone()
            if not product:
                raise HTTPException(422, 'This product is unavailable.')
            lines.append((item.product_id, product['name'], item.quantity, product['price_pence']))
        total = sum(qty * price for _, _, qty, price in lines)
        if total != body.total_pence:
            raise HTTPException(409, 'Prices changed. Reload the page and review your cart.')
        count = db.execute('SELECT count(*) FROM demo_checkouts WHERE customer_id=?', (customer,)).fetchone()[0]
        if count >= 50:
            raise HTTPException(409, 'Demo order limit reached. Use an existing order for support.')
        # Reserve RD-1005 for the optional add_demo_order.py fixture.
        taken = {r[0] for r in db.execute('SELECT order_id FROM orders')}
        oid = next((f'RD-{i}' for i in range(1006, 10000) if f'RD-{i}' not in taken), None)
        if not oid:
            raise HTTPException(409, 'No demo order numbers available.')
        db.execute('''INSERT INTO orders (order_id,customer_id,order_status,delivery_status,
            delivery_note,estimated_delivery_date,currency,total_pence,refunded_pence,snapshot_date)
            VALUES (?,?,'processing','not_dispatched','Your demo order is being prepared.',
                    NULL,'GBP',?,0,?)''', (oid, customer, total, date.today().isoformat()))
        db.executemany('''INSERT INTO order_items (order_id,line_number,product_id,product_name,
            quantity,unit_price_pence) VALUES (?,?,?,?,?,?)''',
            [(oid, n, *line) for n, line in enumerate(lines, 1)])
        db.execute('INSERT INTO demo_checkouts VALUES (?,?,?,?)', (*key, signature, oid))
        return {'order_id': oid}


def normalise(text):
    return ' '.join(re.findall(r'[a-z0-9]+', text.casefold()))


def resolve_product(question, customer, db_path=None):
    """Return a unique order reference or a clarification. Never infer identity from text."""
    if re.search(r'\brd\s*[-–]?\s*\d', question, re.I):
        return question, None
    words = ' ' + normalise(question) + ' '
    with closing(connect_existing(db_path, readonly=True)) as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='order_items'").fetchone():
            return question, None
        rows = db.execute('''SELECT o.order_id,o.order_status,o.delivery_status,i.product_name
            FROM orders o JOIN order_items i ON i.order_id=o.order_id
            WHERE o.customer_id=? ORDER BY o.order_id DESC,i.line_number''', (customer,)).fetchall()
        names = {r['product_name'] for r in rows}
        names.update(r[0] for r in db.execute('SELECT name FROM products'))
    aliases = {'Wireless Mouse': 'mouse', 'Everyday Laptop Stand': 'laptop stand',
               'Mechanical Keyboard': 'keyboard', 'USB-C Hub': 'usb c hub',
               'Insulated Travel Mug': 'travel mug'}
    matches = set()
    for name in names:
        label = normalise(name)
        variants = {label, aliases.get(name, label), label.replace('usb c', 'usbc')}
        if any(f' {variant} ' in words for variant in variants):
            matches.add(name)
    if not matches:
        return question, result('Include the product name from My orders or its order number.',
                                'needs_order_number')
    orders = {}
    for row in rows:
        if row['product_name'] in matches:
            status = 'delayed' if row['delivery_status'] == 'delayed' else row['order_status']
            orders.setdefault(row['order_id'], (status, set()))[1].add(row['product_name'])
    if not orders:
        return question, result('No matching purchase found. Check the product name in My orders.',
                                'order_unavailable')
    if len(orders) != 1 or next(iter(orders.values()))[1] != matches:
        choices = ', '.join(f'{oid} ({status})' for oid, (status, _) in list(orders.items())[:5])
        return question, result('Which purchase do you mean? ' + choices +
            '. Please repeat your question with one order number from My orders.', 'needs_one_order')
    oid = next(iter(orders))
    return f'{question} (Order {oid})', None


def with_refund_status(response, question, customer):
    """Use the same read-only records as Refund requests after validated routing."""
    from customer_requests import list_customer_requests
    from order_tools import get_order

    evidence = response.get('evidence') or {}
    status_question = re.search(
        r'\b(refunded|refund status|status of (?:my |the )?refund|where(?: is|.s) my refund|'
        r'refund (?:request|approved|processed|completed|issued)|(?:has|was|is) my refund)\b',
        question, re.I)
    if response['outcome'] == 'order_found' and status_question:
        order = evidence['order']
        oid = order['order_id']
    elif response['tool_used'] == 'check_refund' and response['outcome'] != 'order_unavailable':
        oid = evidence.get('order_id')
        if not oid:
            return response
        order = None
    else:
        return response

    requests = list_customer_requests(customer, limit=1, order_id=oid)['requests']
    if requests:
        request = requests[0]
        amount = f"£{request['amount_pence'] / 100:,.2f}"
        stage = request['status']
        message = {
            'pending_approval': f'Your {amount} request is awaiting staff approval. No refund has been issued.',
            'approved_not_executed': f'Staff approved your {amount} request, but the simulated refund has not been issued yet. You do not need to submit another request.',
            'simulated_completed': f'The simulated refund of {amount} was completed. No real money moved.',
            'rejected': f'Staff declined your {amount} request. No refund was issued for this request.',
            'status_unavailable': 'The refund status could not be verified. Please contact support.',
        }[stage]
    elif status_question:
        if order is None:
            owned = get_order(oid, customer)
            if not owned['ok']:
                return result('No matching order found.', 'order_unavailable')
            order = owned['order']
        recorded = order['refunded_pence']
        stage = 'refund_recorded' if recorded else 'no_refund_recorded'
        message = (f'A simulated refund of £{recorded / 100:,.2f} is recorded.' if recorded
                   else 'No refund or refund request is recorded.')
    else:
        return response
    return result(f'For the whole order {oid}: {message}', 'refund_status',
                  response['tool_used'], {'order_id': oid, 'refund_status': stage})
