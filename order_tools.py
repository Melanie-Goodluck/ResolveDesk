import json
from pathlib import Path


DATA_PATH = Path(__file__).resolve().parent / "data" / "orders.json"


def get_order(order_id: str, customer_id: str) -> dict:
    """Return an order only when it belongs to the specified customer."""
    if not isinstance(order_id, str) or not order_id.strip():
        return {"ok": False, "error": "invalid_order_id"}

    if not isinstance(customer_id, str) or not customer_id.strip():
        return {"ok": False, "error": "invalid_customer_id"}

    order_id = order_id.strip().upper()
    customer_id = customer_id.strip()

    with DATA_PATH.open(encoding="utf-8") as file:
        orders = json.load(file)

    for order in orders:
        if (
            order["order_id"] == order_id
            and order["customer_id"] == customer_id
        ):
            # Return only the fields needed for the investigation.
            return {
                "ok": True,
                "snapshot_date": "2026-10-24",
                "order": {
                    key: value
                    for key, value in order.items()
                    if key != "customer_id"
                },
            }

    # Use the same response for missing and inaccessible orders.
    return {
        "ok": False,
        "error": "order_not_found",
        "message": "No matching order was found for this customer.",
    }