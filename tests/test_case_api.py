import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4
import httpx
from api import app
from auth_store import initialize_auth, create_account, login
from migrate_orders import migrate_orders


class CaseAPITests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.db=Path(temp.name)/'test.sqlite3'
        migrate_orders(self.db,backup=False);initialize_auth(self.db)
        self.tokens={}
        for name,role,customer in [('customer1','customer','CUST-001'),('customer2','customer','CUST-002'),('staff1','staff',None)]:
            create_account(name,'Test password only!',role,customer,self.db)
            self.tokens[name]=login(name,'Test password only!',self.db)['access_token']
        patcher=patch('database.DEFAULT_DB_PATH',self.db);patcher.start();self.addCleanup(patcher.stop)
        self.body={'order_id':'RD-1001','message':'Please assess this delay.','request_id':str(uuid4()),'confirmed':True}

    async def request(self,url='/api/support/cases',account='customer1',body=None):
        headers={'Authorization':'Bearer '+self.tokens[account]} if account else {}
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as client:
            return await client.request('POST' if body is not None else 'GET',url,headers=headers,json=body)

    async def test_end_to_end_trusted_staff_and_customer_projection(self):
        result=await self.request(body=self.body);self.assertEqual(result.status_code,200)
        case=result.json()['case']['case_id']
        queue=await self.request('/api/staff/cases',account='staff1')
        self.assertEqual(queue.json()['total'],1)
        resolved=await self.request('/api/staff/cases/'+case+'/resolve',account='staff1',body={'confirmed':True,'reply':'Please request an updated estimate from the courier.'})
        self.assertEqual(resolved.status_code,200)
        result=await self.request();self.assertEqual(result.headers['cache-control'],'no-store')
        self.assertEqual(result.json()['cases'][0]['status'],'resolved')
        self.assertNotIn('reviewer_id',result.text)
        self.assertEqual((await self.request(account='customer2')).json()['cases'],[])

    async def test_auth_role_and_ownership(self):
        for account,status in [(None,401),('staff1',403),('customer2',404)]:
            self.assertEqual((await self.request(account=account,body=self.body)).status_code,status)
        self.assertEqual((await self.request('/api/staff/cases')).status_code,403)
        self.assertEqual((await self.request('/api/staff/cases/unknown/resolve',body={'confirmed':True,'reply':'Forged'})).status_code,403)
        a=await self.request(body={**self.body,'order_id':'RD-1003'})
        b=await self.request(body={**self.body,'order_id':'RD-9999'})
        self.assertEqual(a.json(),b.json())

    async def test_strict_confirmation_identity_and_validation(self):
        for change in ({'confirmed':False},{'confirmed':'true'},{'customer_id':'CUST-002'},{'message':' '},{'request_id':'x'*36}):
            self.assertEqual((await self.request(body={**self.body,**change})).status_code,422)
        result=await self.request(body=self.body);case=result.json()['case']['case_id']
        for change in ({'confirmed':False},{'reviewer_id':'FAKE'},{'reply':' '}):
            r=await self.request('/api/staff/cases/'+case+'/resolve',account='staff1',body={'confirmed':True,'reply':'Reply',**change})
            self.assertEqual(r.status_code,422)

    async def test_pagination_bounds_and_database_error(self):
        self.assertEqual((await self.request('/api/support/cases?limit=0')).status_code,422)
        with patch('api.list_cases',side_effect=RuntimeError('secret path')):
            result=await self.request();self.assertEqual(result.status_code,503);self.assertNotIn('secret',result.text)

    async def test_case_page_and_assets(self):
        for path in ('/cases','/static/cases.js','/static/case-controller.js','/static/cases.css'):
            self.assertEqual((await self.request(path,account=None)).status_code,200)
