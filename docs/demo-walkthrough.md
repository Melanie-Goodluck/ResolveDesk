# ResolveDesk demo walkthrough

This is a suggested presentation script and verification checklist, not a claim that every step has already been retested. Allow about 8–12 minutes for a full walkthrough, plus local model response time.

## Try the shopping flow

1. In the public demo, select **Try customer**. Add a Monitor Riser to your cart. Change the quantity and check the total before selecting **Review order** and **Place demo order**.
2. Check the confirmation and open **My orders**. The newest purchase appears first with its product names and separate order reference.
3. Ask **Where is my Monitor Riser?** in Support. Buy another in a separate order and ask again. Expect a request to repeat the question with a specific order number.
4. Open the purchase you want, select **Get support for this order**, then check eligibility. Refunds apply to the entire order. Confirm the request and switch to **Try staff** to review it. Approval and execution are separate.
5. **Start a fresh demo** clears the cart and restores the three sample customer orders in a new workspace.

The cart stays in this browser tab. The API checks quantities (1–10 per product), calculates the price from the catalogue, and saves the order and its items together. Retrying the same checkout returns its original reference. Each customer can create up to 50 demo orders. RD-1005 remains reserved for the optional local fixture.

## Prepare

Complete [local setup](local-setup.md) or [Docker setup](docker-setup.md). For Docker, open http://127.0.0.1:8001, keep Docker Desktop and host Ollama running, and check `docker compose ps` and `docker compose exec app python check_ollama.py`.

Have the prompted demo passwords for `customer1` and `staff1` available privately. Do not record them in a presentation or commit them. Use the same browser tab, signing out before switching roles.

Fresh seed data contains four orders across two customers. Customer `CUST-001` sees three:

| Order | Fresh state | Demonstration purpose |
| --- | --- | --- |
| RD-1001 | Shipped, delayed, £65 | Delivery lookup and staff assessment |
| RD-1002 | Processing, not dispatched, £42 | Eligible cancellation/refund workflow |
| RD-1004 | Cancelled, recorded refund £30 | Existing outcome |
| RD-1003 | Belongs to CUST-002 | Ownership boundary check for customer1 |

Refund and case steps below change fictional records. Check existing history before starting. Migrations preserve records; rerunning them is not a reset. If RD-1002 is already completed or otherwise unavailable, show its saved outcome. The optional `add_demo_order.py` adds RD-1005 when absent, but preserves an existing record and is not a repeatable reset mechanism. Do not delete the database or Docker volume to prepare a presentation.

## 1. Browse a product

Open the catalogue, search for a product and open its detail page. Show the image, price, features and product information. Explain why AI-generated images are used: these are fictional products, and the images create a consistent demonstration catalogue without claiming real stock.

**Say:** “ResolveDesk connects product browsing with order support. Purchases and payments are outside this demonstration.”

## 2. Check an owned order

Sign in as customer1 and open My orders. Open RD-1001, then ask Support:

> Where is my order RD-1001?

Compare the response with the order record: shipped, delayed, depot disruption, recorded delivery estimate. Explain that the estimate is seed data, not a fresh courier prediction. Each question needs a product name or order number; the assistant does not remember earlier messages.

**Say:** “The model routes the question. The application checks the signed-in customer's records and formats the factual answer.”

For a boundary check, ask about RD-1003. Confirm that another customer's details are not disclosed. If the result is unexpected, record it as a failure rather than presenting the check as passed. An unavailable model should be reported as unavailable; a loading message is not a successful response.

## 3. Submit a refund request

On Support, use the separate cancellation/refund form for eligible RD-1002. Check eligibility, review the amount and explicitly confirm submission. Open Refund requests to see the saved state.

**Say:** “Asking the assistant is read-only. This separate form records the customer's request. Staff approval and execution still have to happen.”

If a request already exists, demonstrate its history instead of attempting to overwrite it. Do not imply that a shipped delayed order automatically qualifies for cancellation.

## 4. Review and execute as staff

Sign out and sign in as staff1. Open the staff refund workspace and select the pending request. Review the order and amount, choose approval and confirm the decision. Show the saved approval before proceeding.

Then use **Review simulated refund**, review the execution details, and explicitly choose **Execute simulated refund**. Show the saved execution outcome. If it is already completed, use the existing record.

**Say:** “Approval records permission. Execution is a separate action that updates the fictional order and records its history. No money moves.”

Sign out, return as customer1, and check Refund requests and My orders. Verify that the outcome and recorded amount agree. This customer-to-staff-to-customer check should be recorded separately from a simple successful login.

## 5. Request human assessment

As customer1, open Support cases and request assessment of RD-1001 with a message such as “Please assess the delayed delivery.” Confirm submission. If an open case exists, use that case rather than expecting a new message to replace it.

Sign out, return as staff1 and open assessment cases. Review the message and record a factual reply, for example: “The order record shows a delay. Please request an updated delivery estimate from the courier. This assessment does not approve a refund.”

Return as customer1 and show the saved staff reply. Do not claim that the application contacted the courier or emailed the customer; neither happens here.

## 6. Explain persistence and evidence

Show the healthy Docker container and explain that SQLite data lives in a named volume outside the replaceable app container. Normal container recreation preserves it. The native and Docker installations have separate databases.

Show the successful CI run for `86e771f`. Explain the distinction between deterministic application tests, Docker smoke checks, manual browser observations and live model evaluation. The historical sixteen-case model run passed fourteen tasks, and its failures informed a prompt change; a complete current rerun is still pending.

## A short project explanation

“ResolveDesk is my local customer-support portfolio application. It combines a responsive catalogue, authenticated order access, a local model for question routing, and explicit customer and staff workflows. The important design decision is to keep model suggestions separate from application authority: identity, refund rules and writes are controlled by code. I packaged it with Docker and persistent storage and tested the application on Windows and Ubuntu. I also recorded routing failures rather than treating passing application tests as proof of model accuracy.”

## Record the next walkthrough

Fill in observations after running the steps; these boxes are deliberately unchecked.

- [ ] Product search and detail navigation work on desktop and mobile.
- [ ] Customer can see owned order details.
- [ ] Live support answer matches the record; record response time and any error.
- [ ] Another customer's order details are withheld.
- [ ] Customer confirmation creates or displays the correct request.
- [ ] Staff approval and separate execution show the correct saved outcome.
- [ ] Customer history and order state agree after execution.
- [ ] Assessment submission, staff reply and customer tracking work.
- [ ] Logout and role switching clear the previous user's protected view.

Record the date, commit, environment, orders used and actual results. Keep failed or skipped checks visible. Keyboard, screen-reader and measured contrast review require additional checks beyond this presentation.
