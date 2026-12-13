# My Orders API

This update lets the future My Orders page fetch the signed-in customer's orders.
It adds GET /api/orders. It does not add a visual page or change the database structure.

## Install

Stop the API server. Copy the four ZIP files into your existing ResolveDesk project,
keeping the tests and docs folders. Replace api.py and order_tools.py.
No package installation or database migration is needed.

```powershell
python -m unittest discover -s tests -v
python -m uvicorn api:app
```

The full test suite now contains 111 tests: 102 previous tests plus 9 new tests.

## Manual check

Open http://127.0.0.1:8000/docs and refresh. Sign in as customer1 using the existing
POST /api/auth/login endpoint. Paste the access_token into Authorize.

Open GET /api/orders, click Try it out and Execute. Leave limit=20 and offset=0.
Expect 200, total=3, has_more=false and these orders in order-number order:

- RD-1001: shipped, delayed, refunded_pence=0.
- RD-1002: cancelled, refunded_pence=4200 (your saved simulated execution).
- RD-1004: cancelled, refunded_pence=3000 (the original demo record).

RD-1003 must not appear for customer1.

Try limit=1 and offset=0: only RD-1001, total=3, has_more=true.
Try limit=1 and offset=1: only RD-1002, total=3, has_more=true.
Try limit=1 and offset=2: only RD-1004, total=3, has_more=false.

Pagination means returning a long list in smaller pages. Limit is the maximum
number of orders to return; offset is how many to skip. The default limit is 20
and the maximum is 100. Total counts only the signed-in customer's orders.
The default sort is by order number. The browser requests newest=true to show recently inserted orders first. Each order includes a products list with names and quantities. Results are consistent within each request; if orders are
added between page requests, refresh the list.

With no valid session, the endpoint returns 401. Staff accounts receive 403 on
this customer-only route. Customer identity comes from the saved session; passing
a customer_id parameter or X-Customer-ID header cannot change it. An account with
no orders gets 200 and an empty list. Invalid pagination values return 422.
Database failures return a generic 503 error. The response uses Cache-Control:
no-store and excludes customer IDs and authentication details.

The order list contains the current status, delivery note, estimate, currency,
original total and refunded amount. It does not label a refund as pending/approved:
those workflow details require separate endpoints. GET /api/orders/{order_id}/items
continues to provide product names, purchase prices and quantities.

## What the tests cover

Real login sessions, ownership filtering, identity spoofing, missing/revoked sessions,
staff restrictions, bounded pagination, empty results, current refund values,
read-only behaviour and generic errors. No local model calls or real payments occur.

## Save after checking

```powershell
git add api.py order_tools.py tests/test_my_orders.py docs/my-orders.md
git commit -m "Add customer-owned order list with pagination"
git status
```
