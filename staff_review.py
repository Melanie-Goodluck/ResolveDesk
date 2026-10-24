import sqlite3
from contextlib import closing
from pathlib import Path

from approval_store import DEFAULT_DB_PATH


def list_pending_proposals(
    db_path: Path = DEFAULT_DB_PATH,
) -> list[dict]:
    """Read pending proposals without changing the database."""
    db_path = Path(db_path).resolve()

    if not db_path.exists():
        return []

    # Read-only mode prevents this connection from changing records.
    database_uri = db_path.as_uri() + "?mode=ro"

    with closing(
        sqlite3.connect(database_uri, uri=True, timeout=10)
    ) as connection:
        connection.row_factory = sqlite3.Row

        rows = connection.execute(
            """
            SELECT
                proposal_id,
                order_id,
                customer_id,
                amount_pence,
                currency,
                policy_version,
                status,
                created_at,
                assessment_json
            FROM refund_proposals
            WHERE status = 'pending_approval'
            ORDER BY created_at, proposal_id
            """
        ).fetchall()

        return [dict(row) for row in rows]


def main():
    print("ResolveDesk — local staff review demo")
    print("Viewing requests only. No decisions or refunds are executed.\n")

    try:
        proposals = list_pending_proposals()
    except sqlite3.Error as exc:
        print(f"Could not read pending requests: {exc}")
        return

    if not proposals:
        print("No pending refund proposals.")
        return

    print(f"Pending requests: {len(proposals)}")

    for proposal in proposals:
        amount_pence = proposal["amount_pence"]
        amount = f"{amount_pence // 100}.{amount_pence % 100:02d}"

        print("\nRequest:", proposal["proposal_id"])
        print("Order:", proposal["order_id"])
        print("Customer:", proposal["customer_id"])
        print(f"Amount: {proposal['currency']} {amount}")
        print("Status:", proposal["status"])
        print("Policy:", proposal["policy_version"])
        print("Created:", proposal["created_at"])


if __name__ == "__main__":
    main()