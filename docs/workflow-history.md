# Workflow history

This local staff view reads the saved proposal, decision and execution for one request. It does not call the AI, update the order, create tables or execute refunds.

## Install

Copy workflow_history.py into your ResolveDesk root, tests/test_workflow_history.py into tests, and this document into docs. Keep all existing files and your database.

Run the tests:

```powershell
python -m unittest discover -s tests -v
```

Expected total: 56 tests (47 existing and 9 new).

View your completed request:

```powershell
python workflow_history.py 6a074261-0b6c-4de0-8d22-0ec656740f22
```

The output has these sections:

- proposal: what the customer submitted, including amount and policy.
- decision: the staff decision, reviewer label, reason and timestamp; null if none is saved.
- execution: the saved simulated refund, execution ID and timestamp; null if none is saved.
- stage: a summary derived from those records.
- consistency_issues: missing or conflicting evidence found by the checks.

## Stage meanings

| Stage | Meaning |
|---|---|
| pending_approval | No decision has been recorded yet. |
| approved_not_executed | Staff approved the request, but no execution is recorded. |
| rejected | Staff rejected the request. |
| simulated_completed | Approval and matching simulated execution are recorded. |
| needs_investigation | The saved records contain a discrepancy caught by the checks. |

For your completed RD-1002 request, expect simulated_completed, an approved proposal, the staff decision, and the existing execution ID. The proposal remains approved because approval and execution are separate events.

## Terms

Read-only means this connection can read but cannot write to the database. Snapshot means all sections are read from one consistent database state. An audit history is saved evidence of what happened, when and under which recorded identity.

## Limits

This is a developer-operated local staff view. A request ID is not authentication. Staff IDs are demo labels, and this view must not become a public/customer endpoint without authentication and access checks. The history is not tamper-proof; consistency checks catch some discrepancies but cannot prove every record is authentic. It contains successful saved steps, not a complete log of failed attempts, customer clicks or model calls. Real refunds are not performed.

## Tests

Nine new tests cover pending, approved, rejected and completed states; unknown IDs; a missing database; reads leaving the database unchanged; missing decision evidence; and mismatched execution amounts.
