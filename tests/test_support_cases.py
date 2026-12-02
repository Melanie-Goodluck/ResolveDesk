import sqlite3
from contextlib import closing
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4
from unittest.mock import patch
from db_test_support import IsolatedOrdersTestCase
from support_cases import create_case, list_cases, resolve_case, CaseError


class SupportCaseTests(IsolatedOrdersTestCase):
    def create(self,key=None,order='RD-1001',customer='CUST-001',message='Please assess the delay.'):
        return create_case(order,customer,message,key or str(uuid4()),self.db_path)

    def test_read_before_submission_does_not_create_tables(self):
        before=self.db_path.read_bytes()
        self.assertEqual(list_cases('CUST-001',db_path=self.db_path)['cases'],[])
        self.assertEqual(before,self.db_path.read_bytes())

    def test_case_resolution_does_not_change_orders_or_refunds(self):
        with closing(sqlite3.connect(self.db_path)) as c:
            before=c.execute('SELECT * FROM orders ORDER BY order_id').fetchall()
        case=self.create()['case']
        result=resolve_case(case['case_id'],'STAFF-1','Please contact the courier for an updated estimate.',self.db_path)
        self.assertEqual(result['case']['status'],'resolved')
        self.assertFalse(result['refund_executed'])
        with closing(sqlite3.connect(self.db_path)) as c:
            self.assertEqual(before,c.execute('SELECT * FROM orders ORDER BY order_id').fetchall())
        public=list_cases('CUST-001',db_path=self.db_path)['cases'][0]
        self.assertIn('updated estimate',public['reply'])
        for private in ('reviewer_id','assessment_json','customer_id'):
            self.assertNotIn(private,public)

    def test_duplicate_and_retry_after_resolution(self):
        key=str(uuid4());first=self.create(key)
        alias=str(uuid4());second=self.create(alias)
        self.assertFalse(second['created']);self.assertEqual(first['case'],second['case'])
        resolve_case(first['case']['case_id'],'STAFF','Assessment completed.',self.db_path)
        for retry in (key,alias):
            result=self.create(retry)
            self.assertFalse(result['created']);self.assertEqual(result['case']['status'],'resolved')
        self.assertEqual(list_cases('CUST-001',db_path=self.db_path)['total'],1)

    def test_reused_key_with_changed_payload_rejected(self):
        key=str(uuid4());self.create(key)
        with self.assertRaisesRegex(CaseError,'request_id_conflict'):
            self.create(key,message='Different message')

    def test_ownership_and_ineligible_orders(self):
        for order in ('RD-1003','RD-9999'):
            with self.assertRaisesRegex(CaseError,'order_unavailable'):self.create(order=order)
        for order in ('RD-1002','RD-1004'):
            with self.assertRaisesRegex(CaseError,'assessment_not_required'):self.create(order=order)
        self.assertEqual(list_cases('CUST-001',db_path=self.db_path)['total'],0)

    def test_two_customers_have_separate_lists(self):
        self.create()
        self.assertEqual(list_cases('CUST-002',db_path=self.db_path)['cases'],[])
        self.assertEqual(list_cases(staff=True,db_path=self.db_path)['total'],1)

    def test_concurrent_submissions_create_one_case(self):
        with ThreadPoolExecutor(max_workers=4) as pool:
            results=list(pool.map(lambda _:self.create(),range(4)))
        self.assertEqual(sum(r['created'] for r in results),1)
        self.assertEqual(len({r['case']['case_id'] for r in results}),1)

    def test_resolution_is_immutable_and_requires_reply(self):
        case=self.create()['case']['case_id']
        with self.assertRaisesRegex(CaseError,'invalid_request'):resolve_case(case,'STAFF',' ',self.db_path)
        resolve_case(case,'STAFF','Original reply',self.db_path)
        with self.assertRaisesRegex(CaseError,'already_resolved'):resolve_case(case,'OTHER','Replacement',self.db_path)
        self.assertEqual(list_cases(staff=True,status='resolved',db_path=self.db_path)['cases'][0]['reply'],'Original reply')
        self.assertEqual(list_cases(staff=True,status='open',db_path=self.db_path)['total'],0)

    def test_failed_assessment_rolls_back_schema(self):
        before=self.db_path.read_bytes()
        with patch('support_cases.assess_refund',side_effect=RuntimeError('failure')):
            with self.assertRaises(RuntimeError):self.create()
        self.assertEqual(before,self.db_path.read_bytes())

    def test_missing_resolution_creates_no_tables(self):
        before=self.db_path.read_bytes()
        with self.assertRaisesRegex(CaseError,'case_not_found'):resolve_case('missing','STAFF','Reply',self.db_path)
        self.assertEqual(before,self.db_path.read_bytes())
