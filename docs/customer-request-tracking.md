# Customer refund request tracking

## What this feature does

Customers can open My refund requests to follow their own saved requests.
The page reads the database. It does not run the AI, submit a new proposal,
make a staff decision or execute a refund. A link beside the submission form
leads to this page after the customer submits a request.

| Displayed status | Meaning |
| --- | --- |
| Awaiting staff review | The request is saved and waiting for a decision. |
| Approved — not yet executed | Staff approved it, but the approved action has not been carried out. |
| Rejected | Staff rejected this request; this request did not execute a refund. |
| Simulated refund completed | Demo cancellation and refund execution were recorded. No real money moved. |
| Status unavailable | Saved records disagree or required evidence is missing; contact support. |

Each card shows the request ID, order, amount, submission time and any verified
decision/execution times. A View order link opens the existing order details.
Internal staff reasons, staff IDs, assessment JSON and execution IDs are excluded.

## Install and check

Stop Uvicorn and merge this update into your existing ResolveDesk folder.
Replace matching source files; keep data, accounts, database and .venv unchanged.
No package installation, database reset or migration is required.

```powershell
python -m unittest discover -s tests -v
node --test tests/request_history_controller.test.cjs tests/staff_controller.test.cjs tests/refund_controller.test.cjs tests/support_controller.test.cjs
python -m uvicorn api:app
```

Open http://127.0.0.1:8000 and press Ctrl+F5. Sign in with your existing customer
account, then choose My refund requests. CUST-001 should see RD-1002 and RD-1005
as completed simulations if you completed the previous demonstrations. RD-1005
should show GBP 35.00. View order should show cancelled and GBP 35.00 refunded.
The list contains saved proposals, not every order with a pre-existing refund.
For example, an already-refunded seed order without a saved proposal is absent.

Refresh requests fetches the latest saved status. There is no background polling.
Sign out and verify that private cards disappear. A different customer should
see only their own saved proposals, or an empty list if they have none. Do not
reset the database just to produce additional status examples; automated tests
use temporary databases for those scenarios.

## How it works

GET /api/refund-requests requires an active customer session. The server takes
the customer ID from that session, not from a query parameter. A query joins
proposals with their matching owned orders. Count and records are read in one
SQLite transaction, meaning they share one consistent view of the data.

The endpoint accepts limit (1–100, default 20) and offset (zero or greater).
Pagination means displaying a bounded number of records at a time. Records are
ordered newest first, with request ID as a tie breaker. Concurrent new submissions
can shift offset-based pages; Refresh starts again at the newest records.

The output uses an allowlist: only explicitly selected customer-facing fields
are returned. Unknown or inconsistent workflow evidence yields status_unavailable
instead of falsely claiming success. Responses, including authentication errors,
carry Cache-Control: no-store so clients are instructed not to cache private data.

The browser uses a request generation counter and the session token to ignore
responses that belong to an old page load or account. Navigation and logout clear
the view. Failed reads clear old cards and allow a deliberate refresh.

## Validation and scope

New Python tests cover ownership, spoofed query identity, private-field exclusion,
all normal states, inconsistent evidence, pagination, revoked sessions, read-only
behavior and generic database errors. JavaScript tests cover pagination, stale
responses, logout, account changes, failures and requests without a session.
All 168 Python tests and 34 JavaScript controller tests passed in the development environment. Script syntax and referenced page elements were also checked.

This is a local portfolio simulation. Browser confirmation on your Windows
installation remains part of the manual check. No emails or notifications are sent.
