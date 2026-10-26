# Customer web interface

This update adds the customer-facing pages to the existing FastAPI application. HTML defines the page structure, CSS controls appearance and responsive layout, and JavaScript requests data from the existing API. No Node.js installation or new Python dependency is needed to run it.

## Install and run on Windows

1. Stop a running server with Ctrl+C.
2. Extract the update ZIP and copy its contents into your existing ResolveDesk folder. Replace api.py and merge the static, tests and docs folders. Keep your existing database and other project files.
3. From your activated ResolveDesk environment run:

```powershell
python -m unittest discover -s tests -v
python -m uvicorn api:app
```

Open http://127.0.0.1:8000/ in your browser. Do not open index.html directly. The API and pages must run through the same Python server. The existing API documentation remains at /docs.

No migration is needed for this update. The existing order and product migrations must already have been completed.

## What is included

- Public catalogue: six fictional desk and computer products, local SVG illustrations, names, descriptions, prices, search and category filtering.
- Customer sign-in using accounts already created with manage_accounts.py.
- My Orders: customer-owned order list with pagination and delivery status.
- Order detail: historical purchased items, quantities, unit prices, line totals, delivery information and recorded refund amount.
- Sign-out and session-expiry handling, loading messages, retry controls and empty states.

The catalogue price is today's stored catalogue price. Order items show the price saved for that purchase; changing a catalogue price does not rewrite an old order.

This is a fictional support demo. Recorded refunds are simulated. There is no checkout, stock management, payment processing, customer AI chat or staff web workspace in this update. Existing command-line workflows remain available.

## Authentication in simple terms

The server checks the username and password and returns a temporary session token: a short-lived proof that the customer signed in. JavaScript holds it only in page memory and sends it to protected API routes. It is not written to localStorage or sessionStorage. Refreshing or closing the page loses this browser copy and requires signing in again; this alone does not revoke the server session, which expires normally. Successful Sign out revokes it on the server.

The server derives customer identity from the authenticated account. A customer cannot select another customer ID in the interface. Staff accounts cannot use the customer order pages. This local demonstration is not a public production deployment.

## Manual checks on your computer

1. Open the catalogue: six products should appear. Search for keyboard and filter categories.
2. Click My orders while signed out: the sign-in form should appear.
3. Sign in with your existing customer account and password. Do not share your password or token in screenshots.
4. For CUST-001, expect RD-1001, RD-1002 and RD-1004; RD-1003 belongs to another customer and should not appear.
5. Open RD-1001: one laptop stand and two wireless mice total GBP 65.00.
6. Open RD-1002: one USB-C hub totals GBP 42.00. If you completed the earlier simulated refund, its saved cancellation and refund should remain visible.
7. Sign out, then click My orders again: it must require sign-in.
8. Check the layout with a narrow browser window and keyboard Tab navigation.

## Verification and limits

The Python suite passed 115 tests in the development environment, including four new checks for the home page, static assets, blocked file exposure and continued API authentication. JavaScript syntax was checked. Catalogue layout, filtering and signed-out navigation were inspected in a browser using synthetic preview API responses. Full browser sign-in and order viewing against your running Windows backend still need the manual checks above; they are not claimed as end-to-end browser tests.

## Files

api.py serves the home page and static directory. static/index.html, styles.css and app.js implement the interface. static/products contains local demo illustrations. tests/test_customer_web.py checks web-serving behavior. This ZIP contains no database, passwords, tokens or replacement seed data.
