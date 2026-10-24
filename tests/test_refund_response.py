from db_test_support import IsolatedOrdersTestCase
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from agent_demo import investigate


class RefundResponseTests(IsolatedOrdersTestCase):
    def test_staff_review_returns_controlled_message_without_second_ai_call(self):
        tool_call = SimpleNamespace(
            function=SimpleNamespace(
                name="check_refund",
                arguments={"order_id": "RD-1001"},
            )
        )

        model_response = SimpleNamespace(
            done_reason="stop",
            message=SimpleNamespace(
                content="",
                tool_calls=[tool_call],
            ),
        )

        with patch(
            "agent_demo.client.chat",
            return_value=model_response,
        ) as mock_chat:
            answer = investigate("Please refund my delayed order RD-1001.")

        self.assertEqual(
            answer,
            "Your refund request requires staff review under the "
            "demo policy. Please contact support for assessment. "
            "This check has not created a review case or notified staff.",
        )
        mock_chat.assert_called_once()


if __name__ == "__main__":
    unittest.main()