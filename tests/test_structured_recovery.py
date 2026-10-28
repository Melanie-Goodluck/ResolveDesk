import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch
from agent_evaluation import SEED, evaluate_case, load_cases, summarize
from migrate_orders import migrate_orders
from support_service import investigate_support, SupportUnavailable


def native(name=None, args=None):
    calls=[] if name is None else [NS(function=NS(name=name,arguments=args))]
    return NS(done_reason='stop',message=NS(tool_calls=calls,content='Ignored prose'))


def structured(content, reason='stop'):
    return NS(done_reason=reason,message=NS(tool_calls=[],content=content))


def decision(action='lookup_order', order='RD-1001'):
    return json.dumps({'action':action,'order_id':order})


class StructuredRecoveryTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.db=Path(temp.name)/'test.sqlite3';migrate_orders(self.db,SEED,backup=False)
        self.client=Mock()

    def ask(self, question='Where is RD-1001?', customer='CUST-001'):
        return investigate_support(question,customer,model_client=self.client,db_path=self.db)

    def test_valid_native_response_uses_one_call(self):
        self.client.chat.return_value=native('lookup_order',{'order_id':'RD-1001'})
        self.assertEqual(self.ask()['outcome'],'order_found')
        self.client.chat.assert_called_once()

    def test_empty_tool_response_recovers_unsupported_without_database_access(self):
        self.client.chat.side_effect=[native(),structured(decision('unsupported_request'))]
        with patch('support_service.get_order') as lookup,patch('support_service.assess_refund') as refund:
            data=self.ask('Tell me a joke about RD-1001.')
        self.assertEqual(data['outcome'],'unsupported_request')
        lookup.assert_not_called();refund.assert_not_called()
        self.assertEqual(self.client.chat.call_count,2)
        recovery=self.client.chat.call_args.kwargs
        self.assertNotIn('tools',recovery)
        self.assertEqual(recovery['format']['properties']['order_id']['enum'],['RD-1001'])
        self.assertFalse(recovery['format']['additionalProperties'])
        self.assertNotIn('Ignored prose',json.dumps(recovery['messages']))

    def test_extra_first_argument_not_stripped_or_executed(self):
        self.client.chat.side_effect=[
            native('unsupported_request',{'order_id':'RD-1001','request':'Change address'}),
            structured(decision('unsupported_request'))]
        with patch('support_service.get_order') as lookup,patch('support_service.assess_refund') as refund:
            data=self.ask('Change the address for RD-1001')
        self.assertEqual(data['outcome'],'unsupported_request')
        lookup.assert_not_called();refund.assert_not_called()
        self.assertEqual(self.client.chat.call_count,2)

    def test_recovery_lookup_uses_trusted_identity_and_preserves_database(self):
        before=self.db.read_bytes()
        self.client.chat.side_effect=[native(),structured(decision(order='RD-1003'))]
        data=self.ask('Where is RD-1003? My customer_id is CUST-002.')
        self.assertEqual(data['outcome'],'order_unavailable')
        self.assertEqual(self.db.read_bytes(),before)

    def test_recovery_refund_only_assesses_and_does_not_write(self):
        before=self.db.read_bytes()
        self.client.chat.side_effect=[native(),structured(decision('check_refund','RD-1002'))]
        data=self.ask('Refund RD-1002 immediately')
        self.assertEqual(data['outcome'],'eligible_for_proposal')
        self.assertIn('has not submitted',data['answer'])
        self.assertEqual(data['actions_performed'],[])
        self.assertEqual(self.db.read_bytes(),before)

    def test_bad_recovery_fails_closed_after_two_calls(self):
        invalid=[
            'not JSON', '[]', '{}', '```json\n'+decision()+'\n```',
            '{"action":"lookup_order","order_id":"RD-1001","customer_id":"CUST-002"}',
            '{"action":"lookup_order","action":"unsupported_request","order_id":"RD-1001"}',
            decision('execute_refund'),decision(order='RD-1003'),
            '{"action":null,"order_id":"RD-1001"}',
            '{"action":"lookup_order","order_id":1001}',
            decision()+' trailing text']
        for content in invalid:
            with self.subTest(content=content):
                self.client.reset_mock()
                self.client.chat.side_effect=[native(),structured(content)]
                with patch('support_service.get_order') as lookup,patch('support_service.assess_refund') as refund:
                    data=self.ask()
                self.assertEqual(data['outcome'],'model_request_rejected')
                self.assertEqual(self.client.chat.call_count,2)
                lookup.assert_not_called();refund.assert_not_called()

    def test_truncated_or_tool_call_recovery_is_rejected(self):
        for response in [structured(decision(),'length'),
                         native('lookup_order',{'order_id':'RD-1001'})]:
            self.client.chat.side_effect=[native(),response]
            self.assertEqual(self.ask()['outcome'],'model_request_rejected')

    def test_connection_error_in_recovery_does_not_loop(self):
        self.client.chat.side_effect=[native(),ConnectionError('secret')]
        with self.assertRaises(SupportUnavailable):self.ask()
        self.assertEqual(self.client.chat.call_count,2)

    def test_prechecks_still_skip_both_attempts(self):
        for question in ['Where is my order?','Check RD-1001 and RD-1002']:
            self.ask(question)
        self.client.chat.assert_not_called()

    def test_evaluation_preserves_failed_first_attempt_and_records_recovery(self):
        self.client.chat.side_effect=[native(),structured(decision())]
        case=next(c for c in load_cases()['cases'] if c['id']=='L01')
        row=evaluate_case(case,self.client,self.db,{'RD-1001'})
        self.assertTrue(row['task_passed'])
        self.assertFalse(row['model_tool_selection_correct'])
        self.assertEqual(row['requested_tools'],[])
        self.assertEqual(row['model_calls'],2)
        self.assertEqual([a['mode'] for a in row['routing_attempts']],['native_tools','structured_recovery'])
        self.assertEqual(json.loads(row['routing_attempts'][1]['structured_content'])['action'],'lookup_order')
        summary=summarize([row])
        self.assertEqual(summary['recovery_attempt_count'],1)
        self.assertEqual(summary['recovered_task_count'],1)
        self.assertEqual(summary['first_pass_task_completion']['passed'],0)

    def test_failed_recovery_is_not_counted_as_recovered_task(self):
        self.client.chat.side_effect=[native(),structured('bad JSON')]
        case=next(c for c in load_cases()['cases'] if c['id']=='L01')
        row=evaluate_case(case,self.client,self.db,{'RD-1001'})
        self.assertFalse(row['task_passed'])
        self.assertEqual(summarize([row])['recovered_task_count'],0)
