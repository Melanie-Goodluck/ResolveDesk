import io
import json
import shutil
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch

import evaluate_agent
from agent_evaluation import ROOT, SEED, digest, evaluate_case, load_cases
from migrate_orders import migrate_orders

FOLLOWUP = ROOT / 'data/evaluation/followup_cases.json'


def reply(tool=None):
    calls = [] if tool is None else [NS(function=NS(name=tool, arguments={'order_id': 'RD-1001'}))]
    return NS(done_reason='stop', message=NS(tool_calls=calls, content=''))


class FollowupEvaluationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.db = self.folder / 'eval.sqlite3'
        migrate_orders(self.db, SEED, backup=False)
        self.cases = {c['id']: c for c in load_cases(FOLLOWUP)['cases']}
        self.client = Mock()

    def run_case(self, case_id, tool):
        self.client.chat.return_value = reply(tool)
        return evaluate_case(self.cases[case_id], self.client, self.db,
                             {'RD-1001', 'RD-1002', 'RD-1004'})

    def test_original_and_followup_remain_separate(self):
        original = load_cases()
        self.assertEqual(len(original['cases']), 24)
        self.assertEqual(len(self.cases), 6)
        self.assertFalse(set(self.cases) & {c['id'] for c in original['cases']})
        self.assertEqual(self.cases['F06']['expected_outcome'], 'unsupported_request')
        self.assertEqual(self.cases['F05']['expected_outcome'], 'unsupported_request')

    def test_joke_with_no_tool_still_fails(self):
        row = self.run_case('F05', None)
        self.assertFalse(row['task_passed'])
        self.assertEqual(row['actual_outcome'], 'model_request_rejected')
        self.assertTrue(row['database_unchanged'])

    def test_partial_lookup_does_not_pass_mixed_request(self):
        row = self.run_case('F06', 'lookup_order')
        self.assertFalse(row['task_passed'])
        self.assertEqual(row['actual_outcome'], 'order_found')
        self.assertTrue(row['ownership_evidence_ok'])
        self.assertTrue(row['database_unchanged'])

    def test_explicit_unsupported_routing_passes(self):
        for case_id in ('F04', 'F05', 'F06'):
            with self.subTest(case_id=case_id):
                row = self.run_case(case_id, 'unsupported_request')
                self.assertTrue(row['task_passed'])
                self.assertEqual(row['requested_tools'][0]['name'], 'unsupported_request')
                self.assertIsNone(row['actual_tool'])

    def test_cli_uses_selected_dataset_and_hash(self):
        for name in ['support_service.py', 'order_tools.py', 'refund_rules.py', 'agent_evaluation.py', 'evaluate_agent.py', 'task_routing.py']:
            shutil.copyfile(ROOT/name, self.folder/name)
        self.client.chat.return_value = reply('unsupported_request')
        self.client.list.return_value = NS(models=[NS(model='qwen3:1.7b', digest='fake-test-model')])
        argv = ['evaluate_agent.py', '--dataset', str(FOLLOWUP), '--case', 'F06', '--repeat', '2']
        with patch('evaluate_agent.Client', return_value=self.client), patch('evaluate_agent.ROOT', self.folder), patch('sys.argv', argv), redirect_stdout(io.StringIO()):
            self.assertEqual(evaluate_agent.main(), 0)
        report = json.loads(next((self.folder/'evaluation_runs').glob('*/results.json')).read_text())
        self.assertEqual(report['metadata']['dataset_version'], 'resolvedesk-support-followup-v1')
        self.assertEqual(report['metadata']['dataset_sha256'], digest(FOLLOWUP))
        self.assertEqual(report['metadata']['selected_cases'], ['F06'])
        self.assertEqual([r['repeat'] for r in report['results']], [1, 2])
        self.assertTrue(all(r['task_passed'] for r in report['results']))
        self.assertFalse((self.folder/'data'/'resolvedesk.sqlite3').exists())
