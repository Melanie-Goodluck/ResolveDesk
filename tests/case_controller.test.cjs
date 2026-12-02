const {test}=require('node:test');
const assert=require('node:assert/strict');
const {createCaseSession}=require('../static/case-controller.js');
const response=(status,data)=>({ok:status===200,status,json:async()=>data});
test('late response from a previous account is discarded',async()=>{
  let finish;const session=createCaseSession(()=>new Promise(r=>finish=r),()=>{});
  session.reset('customer1');const pending=session.request('/cases');session.reset('customer2');
  finish(response(200,{message:'private'}));assert.equal(await pending,null);
});
test('stale unauthorized response cannot sign out the new account',async()=>{
  let finish,expired=0;const session=createCaseSession(()=>new Promise(r=>finish=r),()=>expired++);
  session.reset('old');const pending=session.request('/cases');session.reset('new');finish(response(401,{}));
  assert.equal(await pending,null);assert.equal(expired,0);
});
test('expired current session clears access',async()=>{
  let expired=0;const session=createCaseSession(async()=>response(401,{}),()=>expired++);
  session.reset('token');assert.equal(await session.request('/cases'),null);assert.equal(expired,1);
  await assert.rejects(session.request('/cases'),/sign in/);
});
test('request uses captured bearer and explicit confirmed body',async()=>{
  const session=createCaseSession(async(url,options)=>{assert.equal(options.headers.Authorization,'Bearer staff');assert.equal(options.credentials,'omit');assert.equal(JSON.parse(options.body).confirmed,true);return response(200,{ok:true});},()=>{});
  session.reset('staff');assert.deepEqual(await session.request('/resolve',{confirmed:true,reply:'Reply'}),{ok:true});
});
