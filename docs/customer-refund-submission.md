# Customer refund request submission

## What this adds

A separate form at the bottom of Support lets a signed-in customer check an order, review the proposed amount and explicitly submit a cancellation/refund request. The AI chat remains read-only. This form uses Python policy rules directly; it does not need a model call.

A proposal is a saved request awaiting staff approval. It is not a completed refund. Staff approval and simulated execution remain separate existing workflows.

## Install

Stop the server. Copy the ZIP contents into the existing ResolveDesk folder, merging folders and replacing matching files. No new dependencies are needed. This update builds on the customer support chat milestone fc4064b.

Run:

```powershell
python -m unittest discover -s tests -v
python add_demo_order.py
python -m uvicorn api:app
```

The setup script backs up the existing SQLite database to data/backups and adds RD-1005 for CUST-001: one Everyday Laptop Stand, quantity 1, historical unit price GBP 35.00. It adds the order and item in one transaction. A transaction means all its changes succeed together or are rolled back together.

Existing orders, approvals, accounts and refunds are preserved. Running the script again preserves RD-1005's current state too. A conflicting RD-1005 record produces an error instead of being overwritten. Do not delete your database or reset RD-1002.

## Browser check

Open http://127.0.0.1:8000, hard refresh with Ctrl+F5, and sign in as customer1. Under My orders verify RD-1005 and its purchase item. Open Support and scroll to Request cancellation and refund.

1. Enter RD-1005 and click Check eligibility. Confirm the preview shows GBP 35.00.
2. Click Leave unsubmitted. No proposal should be saved by this action.
3. Check RD-1005 again and choose Confirm and submit request. Expect a request ID and Awaiting staff approval.
4. Check and submit the same order again. Expect the same pending request ID, with no duplicate created.
5. Check RD-1001 (staff review required), RD-1002 (already refunded in your existing demo), and RD-1003 (not owned by customer1). None should offer a successful new submission.
6. Sign out and sign back in. The confirmation preview must be cleared.
7. Run python staff_review.py in a second terminal. The new RD-1005 proposal should be visible as pending. Do not approve it yet.

A failed network response may leave the outcome uncertain. The page does not retry automatically. Retrying the same order returns an existing pending request if the first submission succeeded.

## Server protection

GET /api/orders/{order_id}/refund-assessment reads the current assessment without saving a proposal.
POST /api/orders/{order_id}/refund-proposals requires confirmed=true, amount_pence, currency and policy_version. The server takes the customer identity from the authenticated session. It rejects extra fields such as customer_id or status.

The displayed terms are compared with the current policy assessment inside the same database transaction used to save a proposal. Changed amounts, policy versions or eligibility cause HTTP 409: check again. Missing or inaccessible orders have the same 404 response. Staff accounts cannot use these customer routes. Private responses use Cache-Control: no-store.

Confirmation records customer intent through an explicit button and strict API field. It is not staff authorization. A malicious client cannot choose an arbitrary refund amount, approve a proposal or execute a refund through these routes.

Pending requests are deduplicated by the existing database index and transaction. This guarantee concerns pending proposals; later workflow states are handled by the existing approval and execution logic.

## Verification and limitations

138 Python tests passed in the prepared source, including nine new tests covering ownership, strict confirmation, changed terms, read-only assessment, repeated and simultaneous submissions, generic database errors, backups and preserving demo changes. Fourteen JavaScript controller tests passed (eight chat tests and six refund-form tests).

Optional developer command, if Node.js is installed:

```powershell
node --test tests/support_controller.test.cjs tests/refund_controller.test.cjs
```

Node.js is not needed to run the application. The tests do not replace the manual Windows browser checks above. This remains a local demonstration; no payment service or staff notification is connected.

## Files changed

api.py exposes authenticated assessment and submission routes. approval_store.py checks the confirmed terms atomically before saving. add_demo_order.py adds the new fictional order safely. static/refund-controller.js handles confirmation, duplicate clicks and stale responses; app.js connects it to the page. index.html and styles.css add the form. The test files verify the server, controller and static asset behavior.
