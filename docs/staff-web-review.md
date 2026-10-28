# Staff review workspace

## What this adds

Open http://127.0.0.1:8000/staff to sign in with an existing staff account.
Staff can browse pending refund proposals, inspect the current order and policy
assessment, and approve or reject a request with a reason and confirmation.
Approval records permission. It does not cancel an order or execute a refund.

Authentication checks who signed in. Role-based access checks whether that account
is allowed to use the staff workspace. The server obtains the reviewer ID from
the saved session, never from a user-supplied reviewer field.
The decision, reason, reviewer and time form an audit record: evidence of who
decided what and why.

## Install this update

Stop Uvicorn with Ctrl+C. Copy the ZIP contents into your existing ResolveDesk
folder, merging static, tests and docs and replacing matching source files.
Do not delete or replace your data folder, database, accounts or virtual environment.
No new packages or database migration are required for this update.

Run in the activated ResolveDesk environment:

```powershell
python -m unittest discover -s tests -v
node --test tests/staff_controller.test.cjs tests/refund_controller.test.cjs tests/support_controller.test.cjs
python -m uvicorn api:app
```

The JavaScript command requires Node.js. Python tests cover the API; the Node tests
cover browser controller logic. Neither replaces checking the browser manually.

## Manual check

1. Open http://127.0.0.1:8000/staff and press Ctrl+F5.
2. Sign in with your existing staff account. Customer accounts are denied.
3. Select your pending RD-1005 request. Check its customer, amount, current order
   status and assessment. If there is no pending request, do not reset the database;
   inspect the existing workflow history first.
4. Choose Approve and enter a reason describing the facts you checked.
5. Click Review decision. Read the confirmation, then try Go back. Nothing is saved.
6. Review again and click Confirm decision to save the approval.
7. The request disappears from the pending queue. The receipt shows the reviewer,
   decision, reason and time. Click View saved decision to inspect the saved result.
8. An approved request should show approved not executed. The order and refunded
   amount remain unchanged. Refund execution is a separate action; see staff-refund-execution.md for the web simulation.

A rejection also leaves the pending queue and cannot be overwritten with another
decision. Use disposable test fixtures for testing both outcomes; do not repeatedly
reset your working demo database.

## How it works

GET /api/staff/proposals returns a bounded page of pending requests.
GET /api/staff/proposals/{proposal_id} returns history, current order and assessment.
POST /api/staff/proposals/{proposal_id}/decision accepts only decision, reason and
confirmed. The body rejects extra fields and requires a real boolean confirmation.

The detail screen is informational: order and assessment are separate reads and
may change while a reviewer looks at the page. Approval rechecks eligibility,
amount, currency and policy inside the decision transaction. A transaction keeps
related database changes together, so the status and decision record are saved
as one operation. Two competing decisions cannot both win.

The browser keeps session tokens only in memory. Signing out clears private
content; late responses from a previous session or selection are ignored. Double
clicking confirmation cannot start two requests from this controller. A failed
save requires reloading the request before another attempt, because a connection
failure can leave the outcome uncertain.

## Scope and limitations

This is a local demo staff workspace, not a payment processor. No LLM is called
for staff decisions. Existing business rules enforce approval eligibility.
The queue defaults to pending requests. The Approved filter also includes completed simulations. Immediately after a
decision, View saved decision opens its record; the existing workflow_history.py
utility remains available for older history.

Validation for this update: 150 Python tests and 22 JavaScript controller tests
passed in the development environment. A synthetic layout preview was inspected.
The authenticated browser flow on your Windows installation still needs the manual
check above. These checks do not constitute a production security or load audit.
