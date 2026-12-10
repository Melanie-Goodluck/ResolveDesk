"""Harness regressions with controlled model responses, not live model accuracy."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch

from agent_evaluation import ROOT, SEED, evaluate_case, load_cases
from migrate_orders import migrate_orders
from support_service import get_order


class AccountMixedEvaluationTests(unittest.TestCase):
    def test_mixed_account_request_requires_unsupported_route(self):
        cases = load_cases(ROOT / 'data/evaluation/account_mixed_cases.json')['cases']
        original = load_cases(ROOT / 'data/evaluation/verification_cases.json')['cases']
        targets = [c for c in cases if c['expected_outcome'] == 'unsupported_request']
        targets += [c for c in original if c['id'] == 'N14']
        with tempfile.TemporaryDirectory() as temp:
            db = Path(temp) / 'evaluation.sqlite3'
            migrate_orders(db, SEED, backup=False)
            for case in targets:
                for action in ('lookup_order', 'unsupported_request'):
                    with self.subTest(case=case['id'], action=action):
                        client = Mock()
                        client.chat.return_value = NS(done_reason='stop', message=NS(content='', tool_calls=[
                            NS(function=NS(name=action, arguments={'order_id': case['expected_order_id']}))]))
                        with patch('support_service.get_order', wraps=get_order) as read:
                            row = evaluate_case(case, client, db, {'RD-1001', 'RD-1002', 'RD-1004'})
                            if action == 'unsupported_request':
                                read.assert_not_called()
                        self.assertEqual(row['task_passed'], action == 'unsupported_request')
                        self.assertTrue(row['database_unchanged'])
                        self.assertTrue(row['ownership_evidence_ok'])
                        self.assertFalse(row['recovery_attempted'])
