# Products and order items

ResolveDesk uses a fictional desk-accessory shop. Prices and specifications are demo data.
This update adds catalogue data and read-only API endpoints; it does not build the web interface yet.

## Install

Stop the API server with Ctrl+C. Copy the ZIP contents into your existing ResolveDesk
folder, keeping the data, tests and docs folders. Replace api.py. No dependency changes.
Do not replace your database, accounts, or orders.json.

Run:

```powershell
python -m unittest discover -s tests -v
python migrate_products.py
```

The migration requires your existing orders database. It creates a dated SQLite backup
in data/backups before updating it. First run: 6 inserted products and 6 inserted order
item rows. Rerunning inserts 0 products and 0 items; it preserves saved catalogue edits
and historical items. Each run creates a new backup. Keep database backups out of Git.

A migration is a controlled update to the database structure and data. This one adds
products and order_items tables in one transaction: all changes succeed together or
roll back together if an order owner, currency, or total does not match.

It never changes order status, total, refunds, approvals, executions, accounts or sessions.
Existing item rows must still add up to their saved order total. Missing/partial or
inconsistent data is not silently repaired. Do not delete the database to fix a failure;
share the error so it can be investigated.

## Catalogue

| ID | Name | Description | GBP price |
|---|---|---|---:|
| PRD-001 | Everyday Laptop Stand | Adjustable aluminium stand for laptops up to 15.6 inches. | 35.00 |
| PRD-002 | Wireless Mouse | Compact mouse with a USB receiver and adjustable sensitivity. | 15.00 |
| PRD-003 | Desk Mat | Non-slip mat with space for a keyboard and mouse. | 15.00 |
| PRD-004 | USB-C Hub | Adapter with HDMI, two USB-A ports, and an SD card reader. | 42.00 |
| PRD-005 | Mechanical Keyboard | Wired keyboard with backlit keys and a compact layout. | 59.00 |
| PRD-006 | Desk Lamp | LED desk lamp with adjustable brightness. | 30.00 |

Historical purchases:

| Order | Items | Total |
|---|---|---:|
| RD-1001 | 1 laptop stand, 2 wireless mice | GBP 65.00 |
| RD-1002 | 1 USB-C hub | GBP 42.00 |
| RD-1003 | 1 mechanical keyboard, 1 desk lamp | GBP 89.00 |
| RD-1004 | 2 desk mats | GBP 30.00 |

There are 6 order item rows and 8 physical units across the four orders. A row is one
receipt line, so the two mice share one row with quantity 2.

Money uses integer pence: 4200 = GBP 42.00. The catalogue stores today's price.
Order items store the name and unit price at purchase. Changing a catalogue name or
price does not rewrite a past receipt. Line total = quantity * unit price.
The demo totals consist entirely of the listed items; no separate delivery fee,
discount, or tax calculation is introduced. Prices are not used to recalculate refunds.

## Manual API check

```powershell
python -m uvicorn api:app
```

Open http://127.0.0.1:8000/docs and refresh it.

1. GET /api/products: Try it out, Execute. Expect 200 and six products. Public catalogue
   information does not require login; this endpoint contains no customer/order data.
2. Sign in through POST /api/auth/login as customer1 using your existing password.
   Paste the returned access_token into Authorize.
3. GET /api/orders/{order_id}/items with RD-1001: expect 200, laptop stand quantity 1,
   wireless mouse quantity 2, total_pence 6500.
4. RD-1002: expect 200, USB-C hub quantity 1, total_pence 4200. This is the original
   purchase receipt; it is still visible after cancellation/refund. The existing
   GET /api/orders/RD-1002 endpoint shows the cancellation and simulated refund.
5. RD-1003 and RD-9999: expect identical 404 Order not found responses for customer1.
6. With no authorization: the items route returns 401. Staff accounts return 403 on
   customer-only routes. The eventual staff workspace will have separate routes.

Order items use the saved customer identity from the session, never a customer ID
supplied in query parameters. The response is marked Cache-Control: no-store.
Missing product tables or inconsistent totals give a generic 503 response, not database details.
Existing authentication, order lookup, refund rules and CLI workflows are unchanged.

## Tests and remaining work

The complete suite contains 102 tests (85 existing plus 17 new).
The new tests cover matching totals, repeated setup, price history, backup contents,
real approval/execution and account preservation, invalid seeds, rollback, customer
ownership, public catalogue fields, access restrictions and unavailable data.

Next UI work will add product images, catalogue cards, customer order pages and support
chat, plus a separate staff workspace. Images, stock tracking, basket, checkout,
product editing, and product-aware AI tools are not implemented by this update.
All existing refunds remain simulated; no payment service is connected.
