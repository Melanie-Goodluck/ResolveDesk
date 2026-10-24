from order_tools import get_order


POLICY_VERSION = "demo-v1"


def assess_refund(order_id: str, customer_id: str, db_path=None, *, connection=None) -> dict:
    """Assess a refund request without changing the order or moving money."""
    lookup = get_order(order_id, customer_id, db_path, connection=connection)

    if not lookup["ok"]:
        return {
            "policy_version": POLICY_VERSION,
            "decision": "order_unavailable",
            "reason": "No matching order was found for this customer.",
            "proposed_amount_pence": None,
        }

    order = lookup["order"]
    total = order.get("total_pence")
    refunded = order.get("refunded_pence")

    # Reject inconsistent money records before applying policy rules.
    if (
        type(total) is not int
        or type(refunded) is not int
        or total <= 0
        or refunded < 0
        or refunded > total
    ):
        return {
            "policy_version": POLICY_VERSION,
            "decision": "staff_review",
            "reason": "The payment amounts need verification.",
            "proposed_amount_pence": None,
        }

    result = {
        "policy_version": POLICY_VERSION,
        "order_id": order["order_id"],
        "currency": order["currency"],
        "proposed_amount_pence": None,
    }

    if refunded == total:
        return {
            **result,
            "decision": "already_refunded",
            "reason": "The recorded order total has already been refunded.",
        }

    if refunded > 0:
        return {
            **result,
            "decision": "staff_review",
            "reason": "A partial refund is recorded and needs staff review.",
        }

    if (
        order["order_status"] == "processing"
        and order["delivery_status"] == "not_dispatched"
    ):
        return {
            **result,
            "decision": "eligible_for_proposal",
            "reason": (
                "The order is processing and has not been dispatched. "
                "Staff must approve cancellation and refund before execution."
            ),
            "proposed_amount_pence": total,
        }

    return {
        **result,
        "decision": "staff_review",
        "reason": "This order requires staff review under the demo policy.",
    }