# Protected customer order lookup

## Install and test

Replace api.py with this update. Add tests/test_order_api.py and this document to their matching folders. No package changes, account setup or database migration are needed.

Stop the existing server with Ctrl+C, then run:

```powershell
python -m unittest discover -s tests -v
python -m uvicorn api:app --host 127.0.0.1 --port 8000
```

Expected total: 85 tests (76 existing plus nine order API tests).

## Manual check

Open http://127.0.0.1:8000/docs and refresh. Login through POST /api/auth/login as customer1. Copy the access_token into the Authorize dialog, without quotes or the word Bearer. If an old token is present, clear it first. Never share passwords, tokens or screenshots of the generated Curl command.

Expand GET /api/orders/{order_id}, select Try it out, and supply each order ID separately:

| Order | Expected status | Expected result |
|---|---|---|
| RD-1001 | 200 | Customer one's delayed order. |
| RD-1002 | 200 | Current database values: cancelled and refunded_pence 4200 after your simulation. |
| RD-1003 | 404 | Order not found; it belongs to another customer. |
| RD-9999 | 404 | The same Order not found response. |

After POST /api/auth/logout, repeating the lookup with that token should return 401. A staff token returns 403 on this customer-only route. A malformed ID such as RD-nope returns 422 for a valid signed-in customer.

## How it works

Authentication resolves the token to an account. Authorization checks that it is a customer account with a customer ID. The order lookup searches for BOTH the order ID and that saved customer ID. Identity is never taken from request query parameters, headers such as X-Customer-ID, or a model response. Another customer's order and an unknown order both return the same 404 response.

The response has an explicit list of permitted order fields. It includes current status, delivery information and integer pence amounts. It excludes the customer ID and account credentials. Responses use Cache-Control: no-store. The endpoint reads only; it does not cancel, refund, create proposals or call the model.

If storage fails, the endpoint returns 503 without exposing database error details. The original snapshot_date remains the fixture's scenario date; it is not a claim that the order was last updated on that date.

## Tests

The nine new tests cover own-order access, cross-customer denial, a second customer, missing/revoked sessions, staff rejection, identity spoofing, malformed IDs, reading current values without mutation, and generic storage errors.

## Product and interface roadmap

The agreed next addition is a demo product catalogue and order items before the browser interface is built. Planned customer pages: product browsing, order details (items, quantities and prices), and support chat with confirmation of eligible requests. Planned staff pages: review queue, decisions and workflow history.

Order items should keep the product name and unit price at purchase time. The catalogue can have a separate current price. Before existing demo orders receive item records, item totals must match the existing order totals; migrations must preserve approvals and simulated executions. Product/order-item data is not included in this update yet.

Payments remain simulated. Checkout, stock management and a full e-commerce backend are not part of this immediate milestone. Customer-facing refund and support endpoints still need to be built and tested. This local demo should remain bound to 127.0.0.1.
