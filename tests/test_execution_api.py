import sqlite3
import unittest
from contextlib import closing
from unittest.mock import patch
import httpx
import test_staff_api as fixtures
from api import app
from staff_decisions import decide_proposal


class ExecutionAPITests(unittest.IsolatedAsyncioTestCase):
    setUp = fixtures.StaffAPITests.setUp
    request = fixtures.StaffAPITests.request

    def approve(self):
        decide_proposal(self.pid, 'approved', self.users['staff1']['user_id'], 'Reviewed', self.db)

    async def execute(self, account='staff1', **changes):
        body={'confirmed':True,'order_id':'RD-1002','amount_pence':4200,'currency':'GBP','policy_version':'demo-v1'}
        return await self.request('/'+self.pid+'/execute', account, {**body,**changes})

    async def test_execution_uses_staff_identity_and_retry_preserves_receipt(self):
        self.approve()
        first=await self.execute();self.assertEqual(first.status_code,200)
        receipt=first.json()['execution']
        self.assertTrue(first.json()['executed_now']);self.assertTrue(first.json()['simulated'])
        self.assertEqual(receipt['executor_id'],self.users['staff1']['user_id'])
        again=await self.execute('staff2')
        self.assertFalse(again.json()['executed_now']);self.assertEqual(again.json()['execution'],receipt)
        self.assertEqual(first.headers['cache-control'],'no-store')
        detail=(await self.request('/'+self.pid)).json()
        self.assertEqual(detail['stage'],'simulated_completed')
        self.assertEqual(detail['order']['order_status'],'cancelled')
        self.assertEqual(detail['order']['refunded_pence'],4200)

    async def test_customer_anonymous_and_revoked_staff_denied(self):
        self.approve()
        for account,status in [(None,401),('customer1',403)]:
            self.assertEqual((await self.execute(account)).status_code,status)
        from auth_store import logout
        logout(self.tokens['staff1'],self.db)
        self.assertEqual((await self.execute()).status_code,401)
        with closing(sqlite3.connect(self.db)) as c:
            self.assertEqual(c.execute("SELECT refunded_pence FROM orders WHERE order_id='RD-1002'").fetchone()[0],0)

    async def test_pending_and_rejected_cannot_execute(self):
        self.assertEqual((await self.execute()).status_code,409)
        decide_proposal(self.pid,'rejected','reviewer','Rejected',self.db)
        self.assertEqual((await self.execute()).status_code,409)

    async def test_confirmation_validation_and_spoofed_fields(self):
        self.approve()
        for changes in ({'confirmed':False},{'confirmed':'true'},{'executor_id':'fake'},{'amount_pence':True},{'amount_pence':0}):
            self.assertEqual((await self.execute(**changes)).status_code,422)
        for changes in ({'amount_pence':4300},{'order_id':'RD-1001'},{'policy_version':'demo-v2'}):
            self.assertEqual((await self.execute(**changes)).status_code,409)
        self.assertEqual((await self.request('/'+self.pid)).json()['stage'],'approved_not_executed')

    async def test_current_order_change_and_missing_approval_evidence_block(self):
        self.approve()
        with closing(sqlite3.connect(self.db)) as c:
            c.execute("UPDATE orders SET order_status='shipped' WHERE order_id='RD-1002'");c.commit()
        self.assertEqual((await self.execute()).status_code,409)
        with closing(sqlite3.connect(self.db)) as c:
            c.execute('DELETE FROM proposal_decisions');c.commit()
        self.assertEqual((await self.execute()).status_code,409)

    async def test_approved_queue_includes_completed_and_survives_reload(self):
        self.approve()
        before=self.db.read_bytes()
        queue=await self.request(params={'status':'approved'})
        self.assertEqual(queue.json()['total'],1);self.assertEqual(before,self.db.read_bytes())
        await self.execute()
        self.assertEqual((await self.request(params={'status':'approved'})).json()['total'],1)
        self.assertEqual((await self.request()).json()['total'],0)
        self.assertEqual((await self.request(params={'status':'unexpected'})).status_code,422)

    async def test_unknown_and_generic_failure(self):
        self.approve()
        old=self.pid;self.pid='unknown'
        self.assertEqual((await self.execute()).status_code,404);self.pid=old
        with patch('refund_execution.execute_simulated_refund',side_effect=sqlite3.OperationalError('secret database path')):
            response=await self.execute()
        self.assertEqual(response.status_code,503);self.assertNotIn('secret database path',response.text)

    async def test_concurrent_api_execution_records_once(self):
        import asyncio
        self.approve()
        results=await asyncio.gather(self.execute(),self.execute('staff2'))
        self.assertEqual([r.status_code for r in results],[200,200])
        self.assertEqual(sum(r.json()['executed_now'] for r in results),1)
        self.assertEqual(results[0].json()['execution'],results[1].json()['execution'])
