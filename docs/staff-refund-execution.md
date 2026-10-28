# Staff web simulated refund execution

## Meaning of this milestone

Staff approval gives permission. Execution carries out the approved action.
This update connects the existing local refund simulation to the staff website.
It cancels the demo order and records the refund in SQLite. No bank, payment
provider or real money is involved. The AI cannot call this execution endpoint.

The Approved queue contains both approved requests awaiting execution and ones
already completed. Open a request to see its exact stage and execution receipt.
Completed requests do not show an execution button.

## Install

Stop Uvicorn. Merge this update into your existing ResolveDesk project, replacing
matching source files. Keep your data, database, accounts and .venv unchanged.
No new packages or seed migration are needed. The existing execution function
creates its execution table transactionally if necessary.

```powershell
python -m unittest discover -s tests -v
node --test tests/staff_controller.test.cjs tests/refund_controller.test.cjs tests/support_controller.test.cjs
python -m uvicorn api:app
```

Node.js is needed for the JavaScript tests. Open http://127.0.0.1:8000/staff and
press Ctrl+F5 to refresh scripts. Sign in with an existing staff account.

## Manual check with the approved RD-1005 request

1. In Show requests, choose Approved (including completed).
2. Select RD-1005. It should show approved not executed, processing, not dispatched,
   an order total of GBP 35.00 and refunded so far GBP 0.00.
3. Click Review simulated refund. Read the order, amount and policy. Try Go back
   first: that does not change any records.
4. Review again and choose Execute simulated refund.
5. The receipt should identify the execution, authenticated executor, amount and time.
6. Click View saved decision to reload the full record. Expect simulated completed,
   a cancelled order and refunded so far GBP 35.00. The original approval remains.
7. Refresh, sign in again and open the Approved queue. The completed record should
   still be visible, without an execution button.
8. In the customer shop, sign in as the order owner and refresh their orders.
   The order should now show the current cancellation/refund information.

Do not reset the database or reimport seed files to repeat the demonstration.
Use a new demo order for another full workflow.

## Safeguards in simple terms

- Authentication identifies the signed-in person. The staff role restricts who
  can execute. The server supplies the executor ID from the session.
- Confirmation sends the displayed order, amount, currency and policy. The
  server compares them to the saved proposal so changed terms are rejected.
- Eligibility is checked again at execution, even after approval. A newly
  dispatched order or changed amount blocks execution.
- A transaction saves the order change and execution record together. If saving
  fails, neither partial change is kept.
- Idempotency means repeating the same operation has the same effect as doing
  it once. A retry returns the saved receipt, including its original executor.
  Two simultaneous requests cannot create two refunds for the order.
- The browser does not retry writes automatically. If the outcome is uncertain,
  reload the request first. A completed record tells you it succeeded.
- Late results after sign-out are discarded. Tokens are held only in memory.

## API

GET /api/staff/proposals accepts status=pending_approval (default) or
status=approved, with existing bounded limit and offset parameters.

POST /api/staff/proposals/{proposal_id}/execute accepts only:
confirmed (boolean true), order_id, amount_pence, currency, policy_version.
The staff dependency is required. Extra fields such as executor_id are rejected.
A successful response includes simulated=true, executed_now and the saved
execution. Invalid confirmation returns 422, missing requests 404, conflicting
state 409, and unavailable execution 503 with no internal database details.

## Validation and limits

158 Python tests and 27 JavaScript controller tests passed in the development
environment. New tests cover authenticated identity, denied access, stale terms,
changed orders, missing approval evidence, retry receipts, concurrent API calls,
queue reads, cancellation of confirmation and late browser responses.
The authenticated browser flow on Windows requires the manual check above.
This is a portfolio simulation, not integration with an external payment service;
external payment retries would require provider idempotency and reconciliation.
