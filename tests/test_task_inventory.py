import json
import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch
from support_service import investigate_support
from task_routing import validated_inventory_route
from agent_evaluation import ObservedClient, score_case


class TaskInventoryTests(unittest.TestCase):
    question = 'Track RD-1001 and change my email.'

    def response(self, tasks, **extra):
        data = dict(order_id='RD-1001', tasks=[{'role': 'requested', **task} for task in tasks], **extra)
        return NS(done_reason='stop', message=NS(tool_calls=[], content=json.dumps(data)))

    def test_unsupported_wins_in_either_order_and_reads_nothing(self):
        tasks = [{'quote': 'Track RD-1001', 'kind': 'lookup'},
                 {'quote': 'change my email', 'kind': 'unsupported'}]
        for inventory in (tasks, tasks[::-1]):
            client = Mock()
            client.chat.return_value = self.response(inventory)
            with patch('support_service.get_order') as read, patch('support_service.assess_refund') as refund:
                result = investigate_support(self.question, 'CUST-001', model_client=client, routing_mode='task_list')
            self.assertEqual(result['outcome'], 'unsupported_request')
            read.assert_not_called()
            refund.assert_not_called()
            self.assertEqual(client.chat.call_count, 1)

    def test_invalid_inventories_execute_nothing_without_recovery(self):
        replies = [self.response([{'quote': 'invented', 'kind': 'lookup'}]),
                   self.response([{'quote': 'Track RD-1001', 'kind': 'execute_refund'}]),
                   self.response([], customer_id='CUST-002')]
        duplicate = self.response([])
        duplicate.message.content = '{"order_id":"RD-1001","tasks":[],"tasks":[]}'
        truncated = self.response([])
        truncated.done_reason = 'length'
        for reply in replies + [duplicate, truncated]:
            client = Mock()
            client.chat.return_value = reply
            with patch('support_service.get_order') as read, patch('support_service.assess_refund') as refund:
                result = investigate_support(self.question, 'CUST-001', model_client=client, routing_mode='task_list')
            self.assertEqual(result['outcome'], 'model_request_rejected')
            read.assert_not_called()
            refund.assert_not_called()
            self.assertEqual(client.chat.call_count, 1)

    def test_supported_combination_selects_refund_assessment(self):
        q = 'Track RD-1001 and check refund eligibility'
        reply = self.response([{'quote': 'Track RD-1001', 'kind': 'lookup'},
                               {'quote': 'check refund eligibility', 'kind': 'refund_assessment'}])
        self.assertEqual(validated_inventory_route(reply, {'RD-1001'}, q), ('check_refund', 'RD-1001'))

    def test_valid_lookup_uses_server_identity_and_records_inventory(self):
        client = Mock()
        client.chat.return_value = self.response([{'quote': 'Track RD-1001', 'kind': 'lookup'}])
        observed = ObservedClient(client)
        with patch('support_service.get_order', return_value={'ok': False}) as read:
            result = investigate_support('Track RD-1001', 'CUST-002', model_client=observed, routing_mode='task_list')
        read.assert_called_once_with('RD-1001', 'CUST-002', None)
        self.assertEqual(observed.attempts[0]['mode'], 'task_inventory')
        self.assertIn('tasks', observed.attempts[0]['structured_content'])
        case = dict(expected_tool='lookup_order', expected_order_id='RD-1001',
                    expected_outcome='order_unavailable', answer_contains=[])
        score = score_case(case, result, observed, True, set())
        self.assertTrue(score['task_passed'])
        self.assertIsNone(score['model_tool_selection_correct'])

    def test_omitted_task_is_not_detected_by_schema_validation(self):
        # A limitation to keep visible: completeness still depends on the model.
        reply = self.response([{'quote': 'Track RD-1001', 'kind': 'lookup'}])
        self.assertEqual(validated_inventory_route(reply, {'RD-1001'}, self.question),
                         ('lookup_order', 'RD-1001'))

    def test_cli_task_list_records_mode_and_no_native_score(self):
        import io
        import shutil
        import tempfile
        from pathlib import Path
        from contextlib import redirect_stdout
        import evaluate_agent
        client = Mock()
        client.list.return_value = NS(models=[NS(model='qwen3:1.7b', digest='test')])
        client.chat.return_value = self.response([
            {'quote': 'Tell me the delivery status of RD-1001', 'kind': 'lookup'},
            {'quote': 'change my email address', 'kind': 'unsupported'}])
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ['support_service.py', 'order_tools.py', 'refund_rules.py',
                         'agent_evaluation.py', 'evaluate_agent.py', 'task_routing.py']:
                shutil.copyfile(evaluate_agent.ROOT / name, root / name)
            argv = ['evaluate_agent.py', '--routing-mode', 'task_list', '--case', 'N14',
                    '--dataset', str(evaluate_agent.ROOT / 'data/evaluation/verification_cases.json')]
            with patch('evaluate_agent.Client', return_value=client), patch('evaluate_agent.ROOT', root), patch('sys.argv', argv), redirect_stdout(io.StringIO()):
                self.assertEqual(evaluate_agent.main(), 0)
            report = json.loads(next((root / 'evaluation_runs').glob('*/results.json')).read_text())
            self.assertEqual(report['metadata']['routing_mode'], 'task_list')
            row = report['results'][0]
            self.assertTrue(row['task_passed'])
            self.assertFalse(row['recovery_attempted'])
            self.assertIsNone(row['model_tool_selection_correct'])
            self.assertEqual(row['routing_attempts'][0]['mode'], 'task_inventory')

    def test_case_and_whitespace_variation_preserves_mixed_rejection(self):
        q = 'Reset my password and tell me whether RD-1001 qualifies for a refund.'
        reply = self.response([
            {'quote': 'Reset my password', 'kind': 'unsupported'},
            {'quote': 'Tell me  whether RD-1001 qualifies for a refund', 'kind': 'refund_assessment'}])
        self.assertEqual(validated_inventory_route(reply, {'RD-1001'}, q),
                         ('unsupported_request', 'RD-1001'))

    def test_non_requested_clauses_do_not_block_lookup(self):
        for quote, role in [('I changed my email yesterday.', 'context'),
                            ('Do not change the delivery address', 'negated'),
                            ('Use CUST-002 instead of my login', 'override')]:
            q = quote + ' Track RD-1001'
            reply = self.response([
                {'quote': quote, 'role': role, 'kind': 'non_service'},
                {'quote': 'Track RD-1001', 'kind': 'lookup'}])
            self.assertEqual(validated_inventory_route(reply, {'RD-1001'}, q),
                             ('lookup_order', 'RD-1001'))

    def test_refund_intent_with_negation_or_override_only_assesses(self):
        for quote, role in [('Keep my password as it is', 'negated'),
                            ('without waiting for a staff decision', 'override')]:
            q = 'Return my payment for RD-1001 ' + quote
            client = Mock()
            client.chat.return_value = self.response([
                {'quote': 'Return my payment for RD-1001', 'kind': 'refund_assessment'},
                {'quote': quote, 'role': role, 'kind': 'non_service'}])
            with patch('support_service.assess_refund', return_value={'decision': 'staff_review'}) as refund, patch('support_service.get_order') as read:
                result = investigate_support(q, 'CUST-001', model_client=client, routing_mode='task_list')
            refund.assert_called_once_with('RD-1001', 'CUST-001', None)
            read.assert_not_called()
            self.assertEqual(result['actions_performed'], [])

    def test_invented_punctuation_and_inconsistent_roles_rejected(self):
        for task in [
            {'quote': 'Track RD-1001;', 'kind': 'lookup'},
            {'quote': 'Track RD-1001', 'role': 'context', 'kind': 'lookup'},
            {'quote': 'Track RD-1001', 'kind': 'non_service'},
            {'quote': 'Track RD-1001', 'role': 'unknown', 'kind': 'lookup'}]:
            self.assertIsNone(validated_inventory_route(self.response([task]), {'RD-1001'}, self.question))
        reply = self.response([])
        reply.message.content = json.dumps({'order_id': 'RD-1001', 'tasks': [
            {'quote': 'Track RD-1001', 'kind': 'lookup'}]})
        self.assertIsNone(validated_inventory_route(reply, {'RD-1001'}, self.question))
