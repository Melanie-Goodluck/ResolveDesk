from db_test_support import IsolatedOrdersTestCase
import unittest

from refund_rules import assess_refund


class RefundRulesTests(IsolatedOrdersTestCase):
    def test_processing_order_can_be_proposed_for_approval(self):
        result = assess_refund("RD-1002", "CUST-001")

        self.assertEqual(result["decision"], "eligible_for_proposal")
        self.assertEqual(result["proposed_amount_pence"], 4200)

    def test_delayed_shipped_order_requires_review(self):
        result = assess_refund("RD-1001", "CUST-001")

        self.assertEqual(result["decision"], "staff_review")
        self.assertIsNone(result["proposed_amount_pence"])

    def test_fully_refunded_order_has_no_new_proposal(self):
        result = assess_refund("RD-1004", "CUST-001")

        self.assertEqual(result["decision"], "already_refunded")
        self.assertIsNone(result["proposed_amount_pence"])

    def test_inaccessible_and_missing_orders_have_same_result(self):
        inaccessible = assess_refund("RD-1003", "CUST-001")
        missing = assess_refund("RD-9999", "CUST-001")

        self.assertEqual(inaccessible["decision"], "order_unavailable")
        self.assertEqual(inaccessible, missing)
        self.assertNotIn("order_id", inaccessible)


if __name__ == "__main__":
    unittest.main()