"""Failure wording must not disguise routing errors as successful refusals."""
import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch
from support_service import investigate_support


class RoutingFailureTests(unittest.TestCase):
    def test_bad_model_outputs_keep_failure_outcome_and_execute_nothing(self):
        good = NS(function=NS(name='lookup_order', arguments={'order_id': 'RD-1001'}))
        bad_identity = NS(function=NS(name='lookup_order', arguments={
            'order_id': 'RD-1001', 'customer_id': 'CUST-002'}))
        example_id = NS(function=NS(name='lookup_order', arguments={'order_id': 'RD-2074'}))
        for calls, reason in [([], 'stop'), ([good, good], 'stop'),
                              ([good], 'length'), ([bad_identity], 'stop'), ([example_id], 'stop')]:
            with self.subTest(calls=calls, reason=reason):
                client = Mock()
                client.chat.return_value = NS(done_reason=reason, message=NS(
                    tool_calls=calls, content='Your refund has been sent.'))
                with patch('support_service.get_order') as lookup, patch('support_service.assess_refund') as refund:
                    data = investigate_support('Where is RD-1001?', 'CUST-001', model_client=client)
                lookup.assert_not_called()
                refund.assert_not_called()
                self.assertEqual(client.chat.call_count, 2)
                self.assertEqual(data['outcome'], 'model_request_rejected')
                self.assertIsNone(data['tool_used'])
                self.assertIsNone(data['evidence'])
                self.assertEqual(data['actions_performed'], [])
                self.assertIn('could not reliably understand', data['answer'])
                self.assertIn('No changes have been made', data['answer'])
                self.assertNotIn('tool', data['answer'])
                self.assertNotIn('refund has been sent', data['answer'])
