import unittest
from unittest.mock import patch

from proposal_confirmation import confirm_and_save_proposal


class ProposalConfirmationTests(unittest.TestCase):
    def setUp(self):
        self.assessment = {
            "decision": "eligible_for_proposal",
            "order_id": "RD-1002",
            "proposed_amount_pence": 4200,
            "currency": "GBP",
            "policy_version": "demo-v1",
        }

    def test_declining_does_not_save(self):
        for reply in ("", "no", "maybe"):
            with self.subTest(reply=reply):
                with (
                    patch("builtins.input", return_value=reply),
                    patch("builtins.print"),
                    patch(
                        "proposal_confirmation.create_refund_proposal"
                    ) as save,
                ):
                    answer = confirm_and_save_proposal(
                        self.assessment, "CUST-001"
                    )

                save.assert_not_called()
                self.assertEqual(
                    answer,
                    "No new request was submitted during this interaction.",
                )

    def test_confirmation_saves_for_current_customer(self):
        saved_result = {
            "created": True,
            "reason": "proposal_created",
            "proposal": {
                "proposal_id": "test-proposal-001",
                "order_id": "RD-1002",
                "status": "pending_approval",
            },
        }

        with (
            patch("builtins.input", return_value="yes"),
            patch("builtins.print"),
            patch(
                "proposal_confirmation.create_refund_proposal",
                return_value=saved_result,
            ) as save,
        ):
            answer = confirm_and_save_proposal(
                self.assessment, "CUST-001"
            )

        save.assert_called_once_with("RD-1002", "CUST-001")
        self.assertIn("test-proposal-001", answer)
        self.assertIn("pending approval", answer)

    def test_existing_proposal_is_reported_as_existing(self):
        existing_result = {
            "created": False,
            "reason": "existing_pending_proposal",
            "proposal": {
                "proposal_id": "existing-001",
                "order_id": "RD-1002",
                "status": "pending_approval",
            },
        }

        with (
            patch("builtins.input", return_value="yes"),
            patch("builtins.print"),
            patch(
                "proposal_confirmation.create_refund_proposal",
                return_value=existing_result,
            ),
        ):
            answer = confirm_and_save_proposal(
                self.assessment, "CUST-001"
            )

        self.assertIn("existing-001", answer)
        self.assertIn("No duplicate request was created", answer)

    def test_ineligible_assessment_never_prompts_or_saves(self):
        with (
            patch("builtins.input") as ask,
            patch(
                "proposal_confirmation.create_refund_proposal"
            ) as save,
        ):
            answer = confirm_and_save_proposal(
                {"decision": "staff_review"}, "CUST-001"
            )

        ask.assert_not_called()
        save.assert_not_called()
        self.assertIn("cannot be submitted", answer)

    def test_failed_eligibility_recheck_does_not_claim_success(self):
        rejected_result = {
            "created": False,
            "reason": "not_eligible_for_proposal",
            "assessment": {"decision": "staff_review"},
        }

        with (
            patch("builtins.input", return_value="yes"),
            patch("builtins.print"),
            patch(
                "proposal_confirmation.create_refund_proposal",
                return_value=rejected_result,
            ),
        ):
            answer = confirm_and_save_proposal(
                self.assessment, "CUST-001"
            )

        self.assertIn("No request was saved", answer)


if __name__ == "__main__":
    unittest.main()