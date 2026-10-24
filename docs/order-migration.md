# ResolveDesk: move demo orders into SQLite

This update targets the uploaded project at commit 1b9476a. It does not
implement refund execution or authentication.

## Apply the update

1. Stop running ResolveDesk scripts and keep the existing project folder.
2. Extract the update ZIP to a separate folder. Copy its contents into the
   existing ResolveDesk folder, replacing the named source/test files.
   The ZIP contains no database, orders.json, virtual environment, or .git.
3. Add `data/backups/` to the existing .gitignore.
4. In the activated ResolveDesk terminal, run:

   python migrate_orders.py
   python -m unittest discover -s tests -v
   python staff_review.py

The first migration should report inserted=4, total_orders=4 and a backup
path. Existing orders are never updated by the import. A second run should
report inserted=0 and existing_seed_rows_kept=4.

An existing database is backed up using SQLite's backup API into
`data/backups/` before mutation. Keep that backup. Do not commit it to Git.
If validation fails, inspect the error; do not delete the database or seed.

## Behaviour

- Orders are now read from the orders table. JSON is initial seed data only.
- Missing databases are not silently created or populated by runtime lookups.
- Order ownership filtering and output fields remain the same.
- Proposal eligibility is evaluated within the same SQLite transaction as
  proposal creation. Approval checks read orders through the approval
  transaction's connection.
- Approval and reviewer records are not rewritten by the migration.
- Seed validation runs before mutation. A proposal with no matching order
  and owner causes the import transaction to roll back.
- Reimporting does not reset cancellations, refunds, delivery updates or owners.
- The seed snapshot date remains 2026-10-24; migration time is not a new
  delivery-status observation.

## Validation performed

35 tests passed in the assistant's Linux/Python 3.12 environment using the
Ollama Python package 0.6.3. No live model request was made. The tests use
independent temporary SQLite databases. Windows/Python 3.13 validation is
still required on the user's computer.

The actual uploaded database copy was migrated twice: four orders were
inserted on the first run, zero on the second. All columns of the existing
approved proposal and reviewer record matched their pre-migration values.

Eight new migration tests cover repeat imports, changed-order preservation,
database-backed reads, approval/backup preservation, invalid seeds,
transaction rollback for unmatched proposals, missing-database handling,
and approval blocking when the database amount changes.

## Remaining limitations

No money is moved. No staff login is implemented. Duplicate prevention still
covers pending proposals only: an approved proposal can coexist with a later
pending proposal. Execution must add protections at both order and proposal
level before it is implemented. This migration alone does not solve duplicate
refund execution. Orders are now in the same database so those future changes
can be made transactionally.
