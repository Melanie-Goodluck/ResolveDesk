# Staff assessment cases

Customers can explicitly submit an owned order for human assessment when the current demo refund rules return `staff_review`. The read-only assistant still does not create cases automatically.

Visit `/cases` and sign in with an existing customer or staff account. This page has its own in-memory session; it does not reuse the customer shop's session. There is no public registration form.

## Customer flow

1. Open customer support and follow **Submit or track a support case**, or visit `/cases`.
2. Sign in as a customer, enter an order number and message, and confirm submission to staff.
3. The server checks ownership and current eligibility. RD-1001 / CUST-001 is the seeded delayed-order example.
4. The customer sees their own cases and any customer-visible staff reply. Refresh to see updates.

An existing open case is returned rather than creating a duplicate. A new message submitted for that order does not replace or append to the original case. The form explains this. Submission identifiers are stored so the same request remains a retry even after resolution. A genuinely new submission after resolution may create a new case if the order still requires assessment.

## Staff flow

1. Follow **Staff assessment cases** from the refund workspace, or visit `/cases`.
2. Sign in with a staff account and review the open queue.
3. Enter a customer-visible reply, explicitly confirm it, and resolve the case.
4. The recorded reply and reviewer identity cannot be overwritten through this API. Use the Resolved filter to read it again.

Staff must only describe actions actually taken. Resolving a case records an answer; it does not authorize or execute a refund, change an order, override refund policy, contact a courier, or send an email. Refund decisions remain in the separate existing workflow. This milestone does not add policy exceptions for shipped orders, external notifications, attachments, ongoing message threads, or reassignment.

## API

- `GET /api/support/cases`: customer-owned paginated cases.
- `POST /api/support/cases`: confirmed submission with `order_id`, `message`, and UUID `request_id`.
- `GET /api/staff/cases?status=open`: staff queue, also accepts `resolved`.
- `POST /api/staff/cases/{case_id}/resolve`: confirmed customer-visible `reply`; reviewer comes from the authenticated session.

Lists accept `limit` (1–100) and nonnegative `offset`. Customer results omit reviewer identity and internal assessment snapshots. Private API responses use `Cache-Control: no-store`. All text is rendered with textContent, not HTML.

## Database

The first successful submission creates `support_cases` and `support_case_submissions` within the same transaction. No destructive migration or seed reset is needed. The existing database must already exist. Reads do not create tables. Writes use `BEGIN IMMEDIATE`; a partial unique index allows only one open case for each customer/order pair. Failure rolls back the transaction. Connections are explicitly closed for Windows compatibility.

## Verification

```powershell
python -m unittest discover -s tests -v
node --test tests/support_controller.test.cjs tests/refund_controller.test.cjs tests/staff_controller.test.cjs tests/request_history_controller.test.cjs tests/case_controller.test.cjs
```

Development validation: 215 Python tests passed on Python 3.12/Linux; 38 JavaScript tests passed. Tests use disposable databases and mocked model responses. No real-model evaluation was needed for this non-model workflow. Live browser validation was unavailable in the development environment, so complete the local walkthrough below before committing.

## Local walkthrough

Start the existing app:

```powershell
python -m uvicorn api:app --host 127.0.0.1 --port 8000
```

1. Open `http://127.0.0.1:8000/cases` and sign in with your existing customer account linked to CUST-001.
2. Submit RD-1001 with “Please assess the delayed delivery,” checking the confirmation box. It should show Awaiting staff assessment.
3. Repeat the submission while it is open. It should return the existing case.
4. Sign out on the cases page and sign in as your staff account. Confirm the case appears in the Open queue.
5. Reply “The order is delayed. Please request an updated estimate from the courier. No refund has been approved by this assessment.” Confirm and resolve.
6. Switch the filter to Resolved and check the saved reply.
7. Sign out and sign in as the original customer. Check the same reply appears. RD-1001 must remain shipped/delayed, with no new refund recorded.
8. Check at a narrow/mobile width; no form or text should overflow.

The separate page is a functional addition using the existing styling. The planned full redesign follows this milestone.
