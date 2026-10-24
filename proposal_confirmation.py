from approval_store import create_refund_proposal


def confirm_and_save_proposal(
    assessment: dict,
    customer_id: str,
) -> str:
    """Ask the demo customer before saving a pending proposal."""
    if assessment.get("decision") != "eligible_for_proposal":
        return "This assessment cannot be submitted as a refund proposal."

    order_id = assessment["order_id"]
    amount_pence = assessment["proposed_amount_pence"]
    currency = assessment["currency"]

    # Format whole-number pence without floating-point calculations.
    amount = f"{amount_pence // 100}.{amount_pence % 100:02d}"

    print("\nProposed cancellation and refund request")
    print("Order:", order_id)
    print(f"Amount: {currency} {amount}")
    print("Staff approval will be required.")
    print("Submitting does not cancel the order or issue a refund.")

    confirmation = input(
        "\nType yes to submit, or press Enter to leave it unsubmitted: "
    ).strip().lower()

    if confirmation != "yes":
        return "No new request was submitted during this interaction."

    # Recheck eligibility when saving; do not trust the displayed
    # assessment as permission to insert a proposal.
    result = create_refund_proposal(order_id, customer_id)

    if result["reason"] == "proposal_created":
        proposal = result["proposal"]
        return (
            f"Request {proposal['proposal_id']} was saved for "
            f"order {proposal['order_id']}. Status: pending approval. "
            "No cancellation or refund was executed by this submission."
        )

    if result["reason"] == "existing_pending_proposal":
        proposal = result["proposal"]
        return (
            f"Order {proposal['order_id']} already has pending request "
            f"{proposal['proposal_id']}. No duplicate request was created."
        )

    return (
        "No request was saved because the order no longer qualifies "
        "for a proposal. Please contact support for assessment."
    )