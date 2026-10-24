from db_test_support import IsolatedOrdersTestCase
import unittest
from unittest.mock import patch

from agent_demo import investigate
from order_tools import get_order


class OrderLookupTests(IsolatedOrdersTestCase):
    def test_customer_can_access_own_order(self):
        result = get_order("RD-1001", "CUST-001")

        self.assertTrue(result["ok"])
        self.assertEqual(result["order"]["order_id"], "RD-1001")
        self.assertEqual(result["order"]["delivery_status"], "delayed")

    def test_other_customer_order_matches_unknown_order_response(self):
        inaccessible = get_order("RD-1003", "CUST-001")
        nonexistent = get_order("RD-9999", "CUST-001")

        self.assertFalse(inaccessible["ok"])
        self.assertEqual(inaccessible, nonexistent)
        self.assertNotIn("order", inaccessible)

    def test_missing_delivery_estimate_stays_missing(self):
        result = get_order("RD-1002", "CUST-001")

        self.assertTrue(result["ok"])
        self.assertIsNone(result["order"]["estimated_delivery_date"])

    def test_missing_order_number_does_not_call_model(self):
        with patch("agent_demo.client.chat") as mock_chat:
            answer = investigate("My order has not arrived.")

        mock_chat.assert_not_called()
        self.assertIn("Please provide your order number", answer)

    def test_malformed_order_number_does_not_call_model(self):
        with patch("agent_demo.client.chat") as mock_chat:
            answer = investigate("Please check RD-10012.")

        mock_chat.assert_not_called()
        self.assertIn("Please provide your order number", answer)


if __name__ == "__main__":
    unittest.main()