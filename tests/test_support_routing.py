import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch
from support_service import investigate_support


class SupportRoutingTests(unittest.TestCase):
    def ask(self, args, content='Your address has been changed.'):
        client = Mock()
        client.chat.return_value = NS(done_reason='stop', message=NS(content=content,
            tool_calls=[NS(function=NS(name='unsupported_request', arguments=args))]))
        return investigate_support('Change the address for RD-1001', 'CUST-001', model_client=client)

    def test_unsupported_does_not_read_orders_or_show_model_prose(self):
        with patch('support_service.get_order') as lookup, patch('support_service.assess_refund') as refund:
            data = self.ask({'order_id': 'RD-1001'})
        lookup.assert_not_called()
        refund.assert_not_called()
        self.assertEqual(data['outcome'], 'unsupported_request')
        self.assertIsNone(data['tool_used'])
        self.assertIsNone(data['evidence'])
        self.assertEqual(data['actions_performed'], [])
        self.assertIn('No changes have been made', data['answer'])
        self.assertNotIn('has been changed', data['answer'])

    def test_unsupported_still_validates_arguments(self):
        for args in ({}, {'order_id': 'RD-1002'}, {'order_id': 'RD-1001', 'customer_id': 'CUST-002'}):
            with self.subTest(args=args):
                self.assertEqual(self.ask(args)['outcome'], 'model_request_rejected')

    def test_missing_tool_is_not_relabelled_as_unsupported(self):
        client = Mock()
        client.chat.return_value = NS(done_reason='stop', message=NS(tool_calls=[], content='Sorry'))
        data = investigate_support('Where is RD-1001?', 'CUST-001', model_client=client)
        self.assertEqual(data['outcome'], 'model_request_rejected')
        self.assertEqual(client.chat.call_count, 2)
