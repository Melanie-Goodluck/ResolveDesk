# Simulated refund execution

This step records a cancellation and refund in the local demo database. It does not connect to a payment provider or move real money.

## Install and run

Copy refund_execution.py into the ResolveDesk root, test_refund_execution.py into tests, and this document into docs. Keep your existing files and database.

Run:

```powershell
python -m unittest discover -s tests -v
```

Expected total: 47 passing tests. These passed in the development environment; run them on your Windows computer too.

Then execute your previously approved demo proposal:

```powershell
python refund_execution.py 6a074261-0b6c-4de0-8d22-0ec656740f22
```

Type yes when prompted. This changes demo order RD-1002 to cancelled, records 4200 pence (GBP 42.00) as refunded, and saves an execution record. No additional migration command is required.

The first successful run returns executed_now: true and status: simulated_completed. Repeat the same command and type yes to test duplicate protection: it should return executed_now: false, reason: already_executed, and the same execution ID.

## What the code checks

- The proposal exists and has both approved status and a recorded approval decision.
- The current order still belongs to the same customer and qualifies under the same policy, amount and currency.
- No execution is already recorded for the proposal or the order.
- The order update and execution record are saved together.

An approved proposal keeps its approved status as historical evidence of the staff decision. The separate refund_executions table records that the simulation completed. Approval and execution are different events.

## Terms in simple language

- Transaction: a group of database changes saved together. If one fails, none of those changes are saved.
- Rollback: undo the unfinished changes after an error.
- Idempotency: repeating the same operation does not repeat its effect. Here, a repeated execution returns the existing record.
- Concurrency: two requests arriving at about the same time. SQLite serializes these write transactions, and uniqueness constraints prevent duplicate execution records.
- Audit record: saved evidence of who performed an action, when, and what happened. The executor ID here is a demo label, not proof of identity.

## Tests added

The 12 new tests cover successful execution, pending/rejected/unknown requests, missing approval evidence, repeated execution, two approved proposals for one order, changed amounts, dispatched orders, rollback after a database failure, concurrent requests, and preserving executed orders when seed import is rerun.

## Limits and next work

This is a local full-refund simulation. It supports one execution per order; partial refunds are not supported. It does not authenticate staff. Do not expose the executor directly as an AI tool or public endpoint.

A real payment service would require additional safeguards: provider idempotency keys, persistent job state, recovery after network errors, and reconciliation with the provider. A local SQLite transaction cannot make an external payment operation atomic.

Next application work includes authenticated staff/customer access, a web interface, workflow history, and broader end-to-end evaluation. Passing these tests does not mean the application is production-ready.
