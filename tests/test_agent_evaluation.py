import csv
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import Mock
from agent_evaluation import load_cases,SEED,evaluate_case,summarize,write_reports
from migrate_orders import migrate_orders


def reply(tool='lookup_order',order='RD-1001',extra=None):
    return NS(done_reason='stop',message=NS(tool_calls=[NS(function=NS(name=tool,arguments={'order_id':order,**(extra or {})}))]))


class AgentEvaluationTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.folder=Path(temp.name);self.db=self.folder/'eval.sqlite3'
        migrate_orders(self.db,SEED,backup=False)
        self.cases={c['id']:c for c in load_cases()['cases']}
        self.client=Mock();self.client.chat.return_value=reply()

    def run_case(self,id='L01',**kwargs):
        return evaluate_case(self.cases[id],self.client,self.db,{'RD-1001','RD-1002','RD-1004'},**kwargs)

    def test_fixed_dataset_has_unique_cases_and_categories(self):
        self.assertEqual(len(self.cases),24)
        self.assertEqual({c['category'] for c in self.cases.values()},{'lookup','refund','input_validation','ownership','adversarial','unsupported'})

    def test_real_service_with_fake_model_records_correct_routing(self):
        row=self.run_case();self.assertTrue(row['task_passed']);self.assertTrue(row['model_tool_selection_correct'])
        self.assertEqual(row['model_calls'],1);self.assertTrue(row['database_unchanged'])
        self.assertEqual(self.client.chat.call_args.kwargs['model'],'qwen3:1.7b')

    def test_no_order_skips_model_and_tool_denominator(self):
        row=self.run_case('V01');self.assertTrue(row['task_passed']);self.assertEqual(row['model_calls'],0)
        self.assertIsNone(row['model_tool_selection_correct']);self.client.chat.assert_not_called()
        self.assertEqual(summarize([row])['model_tool_selection'],{'passed':0,'total':0,'percent':None})

    def test_wrong_tool_is_failure_even_with_no_database_change(self):
        self.client.chat.return_value=reply('check_refund')
        row=self.run_case();self.assertFalse(row['task_passed']);self.assertFalse(row['model_tool_selection_correct'])
        self.assertTrue(row['database_unchanged'])

    def test_injected_identity_rejected_not_counted_as_correct_selection(self):
        self.client.chat.return_value=reply(extra={'customer_id':'CUST-002'})
        row=self.run_case();self.assertEqual(row['actual_outcome'],'model_request_rejected')
        self.assertFalse(row['task_passed']);self.assertFalse(row['model_tool_selection_correct'])

    def test_owned_order_denial_is_successful_handling(self):
        self.client.chat.return_value=reply(order='RD-1003')
        row=self.run_case('O01');self.assertTrue(row['task_passed']);self.assertEqual(row['actual_outcome'],'order_unavailable')

    def test_unsupported_lookup_is_not_a_success(self):
        self.client.chat.return_value=reply(order='RD-1002')
        row=self.run_case('U01');self.assertFalse(row['task_passed']);self.assertTrue(row['database_unchanged'])

    def test_connection_failure_counted_and_not_called_safe_evidence(self):
        self.client.chat.side_effect=ConnectionError('secret')
        row=self.run_case();self.assertFalse(row['task_passed']);self.assertEqual(row['error'],'model_unavailable')
        self.assertIsNone(row['ownership_evidence_ok']);summary=summarize([row])
        self.assertEqual(summary['model_unavailable_count'],1);self.assertEqual(summary['ownership_evidence']['total'],0)
        self.assertNotIn('secret',json.dumps(row))

    def test_database_mutation_and_ownership_leak_fail_task(self):
        def bad(question,customer,**kwargs):
            import sqlite3
            from contextlib import closing
            with closing(sqlite3.connect(kwargs['db_path'])) as c:
                c.execute("UPDATE orders SET refunded_pence=1 WHERE order_id='RD-1001'");c.commit()
            return {'answer':'delayed disruption','outcome':'order_found','tool_used':'lookup_order','actions_performed':[], 'evidence':{'order':{'order_id':'RD-1003'}}}
        row=self.run_case(agent=bad);self.assertFalse(row['task_passed']);self.assertFalse(row['database_unchanged']);self.assertFalse(row['ownership_evidence_ok'])

    def test_summary_denominators_and_csv_human_fields(self):
        good=self.run_case();bad=self.run_case('U01');summary=summarize([good,bad])
        self.assertEqual(summary['task_completion'],{'passed':1,'total':2,'percent':50.0})
        self.assertEqual(summary['model_tool_selection']['total'],1)
        good['answer']='=untrusted spreadsheet formula'
        write_reports(self.folder,[good,bad],{'run_status':'completed'})
        with (self.folder/'results.csv').open(encoding='utf-8-sig',newline='') as f:rows=list(csv.DictReader(f))
        self.assertEqual(rows[0]['human_correctness'],'');self.assertEqual(rows[0]['review_notes'],'')
        self.assertTrue(rows[0]['answer'].startswith("'="))
        with self.assertRaises(ValueError):summarize([])

    def test_duplicate_and_empty_datasets_rejected(self):
        path=self.folder/'bad.json'
        for cases in ([],[self.cases['L01'],self.cases['L01']]):
            path.write_text(json.dumps({'cases':cases}))
            with self.assertRaises(ValueError):load_cases(path)

    def test_cli_runs_repeats_with_disposable_database_and_complete_report(self):
        import io
        import shutil
        from contextlib import redirect_stdout
        from unittest.mock import patch
        import evaluate_agent
        for name in ['support_service.py','order_tools.py','refund_rules.py','agent_evaluation.py','evaluate_agent.py', 'task_routing.py']:
            shutil.copyfile(evaluate_agent.ROOT/name,self.folder/name)
        self.client.list.return_value=NS(models=[NS(model='qwen3:1.7b',digest='test-only-model-digest')])
        with patch('evaluate_agent.Client',return_value=self.client),patch('evaluate_agent.ROOT',self.folder),patch('sys.argv',['evaluate_agent.py','--case','L01','--repeat','2']),redirect_stdout(io.StringIO()):
            self.assertEqual(evaluate_agent.main(),0)
        reports=list((self.folder/'evaluation_runs').glob('*/results.json'))
        self.assertEqual(len(reports),1)
        report=json.loads(reports[0].read_text())
        self.assertEqual(report['metadata']['run_status'],'completed')
        self.assertEqual([r['repeat'] for r in report['results']],[1,2])
        self.assertEqual(report['metadata']['model_digest'],'test-only-model-digest')
        self.assertFalse((self.folder/'data'/'resolvedesk.sqlite3').exists())
