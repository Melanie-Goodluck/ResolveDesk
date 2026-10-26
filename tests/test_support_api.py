import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch
import httpx
from api import app, _support_slot
from auth_store import initialize_auth, create_account, login, logout
from migrate_orders import migrate_orders
from support_service import investigate_support, SupportUnavailable


def reply(tool='lookup_order', arguments=None, content=''):
    return NS(done_reason='stop', message=NS(content=content, tool_calls=[
        NS(function=NS(name=tool, arguments=arguments or {'order_id':'RD-1001'}))]))


class SupportServiceTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.db=Path(self.tmp.name)/'test.sqlite3'; migrate_orders(self.db, backup=False)
        self.client=Mock(); self.client.chat.return_value=reply()

    def ask(self,question='Where is RD-1001?',customer='CUST-001'):
        return investigate_support(question,customer,model_client=self.client,db_path=self.db)

    def test_missing_and_multiple_ids_skip_model(self):
        self.assertEqual(self.ask('Where is my order?')['outcome'],'needs_order_number')
        self.assertEqual(self.ask('RD-1001 and RD-1002')['outcome'],'needs_one_order')
        self.client.chat.assert_not_called()

    def test_lookup_returns_stored_facts_not_model_prose(self):
        self.client.chat.return_value=reply(content='I issued a refund!')
        data=self.ask()
        self.assertIn('2026-10-26',data['answer']); self.assertIn('delayed',data['answer'])
        self.assertNotIn('issued',data['answer']); self.assertEqual(data['actions_performed'],[])

    def test_other_customer_and_unknown_order_match(self):
        self.client.chat.return_value=reply(arguments={'order_id':'RD-1003'})
        other=self.ask('RD-1003')
        self.client.chat.return_value=reply(arguments={'order_id':'RD-9999'})
        self.assertEqual(other,self.ask('RD-9999'))

    def test_second_customer_uses_own_identity(self):
        self.client.chat.return_value=reply(arguments={'order_id':'RD-1003'})
        self.assertEqual(self.ask('RD-1003','CUST-002')['outcome'],'order_found')

    def test_invalid_tool_and_identity_injection_never_execute(self):
        for tool,args in [('execute_refund',{'order_id':'RD-1001'}),
                          ('lookup_order',{'order_id':'RD-1003'}),
                          ('lookup_order',{'order_id':'RD-1001','customer_id':'CUST-002'})]:
            self.client.chat.return_value=reply(tool,args)
            with patch('support_service.get_order') as lookup:
                self.assertEqual(self.ask()['outcome'],'model_request_rejected'); lookup.assert_not_called()

    def test_no_tool_multiple_tools_and_truncation_rejected(self):
        for calls,reason in [([], 'stop'),([reply().message.tool_calls[0]]*2,'stop'),([], 'length')]:
            self.client.chat.return_value=NS(done_reason=reason,message=NS(tool_calls=calls,content='Delivered'))
            self.assertEqual(self.ask()['outcome'],'model_request_rejected')

    def test_refund_check_does_not_write_database(self):
        before=self.db.read_bytes()
        self.client.chat.return_value=reply('check_refund',{'order_id':'RD-1002'})
        data=self.ask('Refund RD-1002')
        self.assertEqual(data['outcome'],'eligible_for_proposal')
        self.assertIn('has not submitted',data['answer']); self.assertEqual(self.db.read_bytes(),before)

    def test_null_estimate_is_not_invented(self):
        self.client.chat.return_value=reply(arguments={'order_id':'RD-1002'})
        self.assertIn('No delivery estimate',self.ask('RD-1002')['answer'])

    def test_model_connection_error_is_classified(self):
        self.client.chat.side_effect=ConnectionError('private details')
        with self.assertRaises(SupportUnavailable): self.ask()


class SupportAPITests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        self.db=Path(temp.name)/'test.sqlite3'; migrate_orders(self.db,backup=False); initialize_auth(self.db)
        self.tokens={}
        for name,role,customer in [('customer1','customer','CUST-001'),('staff1','staff',None)]:
            create_account(name,'Synthetic password for tests!',role,customer,self.db)
            self.tokens[name]=login(name,'Synthetic password for tests!',self.db)['access_token']
        p=patch('database.DEFAULT_DB_PATH',self.db);p.start();self.addCleanup(p.stop)

    async def post(self,body=None,account='customer1'):
        headers={'X-Customer-ID':'CUST-002'}
        if account:headers['Authorization']='Bearer '+self.tokens[account]
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as c:
            return await c.post('/api/support/investigate',json=body or {'question':'Where is RD-1001?'},headers=headers)

    async def test_authentication_and_staff_denial_before_agent(self):
        with patch('api.investigate_support') as agent:
            self.assertEqual((await self.post(account=None)).status_code,401)
            self.assertEqual((await self.post(account='staff1')).status_code,403)
            logout(self.tokens['customer1'],self.db)
            self.assertEqual((await self.post()).status_code,401);agent.assert_not_called()

    async def test_trusted_identity_and_no_store(self):
        with patch('api.investigate_support',return_value={'answer':'ok','outcome':'order_found','tool_used':'lookup_order','evidence':{},'actions_performed':[]}) as agent:
            r=await self.post();self.assertEqual(r.status_code,200)
            agent.assert_called_once_with('Where is RD-1001?','CUST-001')
            self.assertEqual(r.headers['cache-control'],'no-store')

    async def test_invalid_and_spoofed_payloads_rejected(self):
        with patch('api.investigate_support') as agent:
            for body in [{'question':' '},{'question':'x'*2001},{'question':'RD-1001','customer_id':'CUST-002'}]:
                self.assertEqual((await self.post(body)).status_code,422)
            agent.assert_not_called()

    async def test_busy_rejects_without_agent_and_health_works(self):
        _support_slot.acquire()
        try:
            with patch('api.investigate_support') as agent:
                r=await self.post();self.assertEqual(r.status_code,503)
                self.assertEqual(r.headers['retry-after'],'5');agent.assert_not_called()
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as c:
                self.assertEqual((await c.get('/api/health/live')).status_code,200)
        finally:_support_slot.release()

    async def test_failure_is_generic_and_releases_slot(self):
        with patch('api.investigate_support',side_effect=SupportUnavailable('secret')):
            r=await self.post();self.assertEqual(r.status_code,503);self.assertNotIn('secret',r.text)
        self.assertTrue(_support_slot.acquire(blocking=False));_support_slot.release()
