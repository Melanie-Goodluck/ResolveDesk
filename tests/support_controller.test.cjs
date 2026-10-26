const {test} = require('node:test');
const assert = require('node:assert/strict');
const {createSupportController} = require('../static/support-controller.js');
function deferred() { let resolve, reject; const promise = new Promise((yes,no) => {resolve=yes; reject=no;}); return {promise,resolve,reject}; }
function setup(request) {
  let token = 'synthetic-session-1';
  const state = {messages:[], errors:[], busy:false, successes:0};
  const controller = createSupportController({request, getToken:()=>token, view:{
    append:(role,text)=>state.messages.push({role,text}),
    pending:value=>state.busy=value,
    error:text=>state.errors.push(text),
    reset:()=>{state.messages=[];},
    success:()=>state.successes++
  }});
  return {controller,state,setToken:value=>token=value};
}
test('sends only the trimmed question and renders returned text', async()=>{
  const sent=[];const s=setup(async q=>{sent.push(q);return {answer:'Order is delayed.'};});
  assert.equal(await s.controller.submit('  Where is RD-1001?  '),true);
  assert.deepEqual(sent,['Where is RD-1001?']);
  assert.deepEqual(s.state.messages,[{role:'customer',text:'Where is RD-1001?'},{role:'assistant',text:'Order is delayed.'}]);
  assert.equal(s.state.busy,false);assert.equal(s.state.successes,1);
});
test('missing session and invalid questions do not send requests',async()=>{
  let calls=0;const s=setup(async()=>{calls++;});
  await s.controller.submit('  ');await s.controller.submit('x'.repeat(2001));
  s.setToken(null);await s.controller.submit('RD-1001');assert.equal(calls,0);
});
test('double submission runs once until the response finishes',async()=>{
  const d=deferred();let calls=0;const s=setup(()=>{calls++;return d.promise;});
  const first=s.controller.submit('RD-1001');assert.equal(s.state.busy,true);
  assert.equal(await s.controller.submit('RD-1002'),false);assert.equal(calls,1);
  d.resolve({answer:'Found.'});await first;assert.equal(s.state.busy,false);
});
test('network failure allows a deliberate retry without automatic duplicate calls',async()=>{
  let calls=0;const s=setup(async()=>{if(++calls===1)throw new Error('Cannot reach server.');return {answer:'Found.'};});
  assert.equal(await s.controller.submit('RD-1001'),false);
  assert.equal(s.state.busy,false);assert.equal(s.state.errors.at(-1),'Cannot reach server.');
  assert.equal(s.state.successes,0);assert.equal(calls,1);
  assert.equal(await s.controller.submit('RD-1001'),true);assert.equal(calls,2);
});
test('sign-out clears messages and drops an old response without unlocking a new request',async()=>{
  const old=deferred(), fresh=deferred();let calls=0;
  const s=setup(()=>++calls===1?old.promise:fresh.promise);
  const first=s.controller.submit('RD-1001');
  s.setToken(null);s.controller.reset();assert.deepEqual(s.state.messages,[]);
  s.setToken('synthetic-session-2');const second=s.controller.submit('RD-1003');
  old.resolve({answer:'Private old reply'});await first;
  assert.equal(s.state.busy,true);assert.equal(s.state.messages.length,1);
  fresh.resolve({answer:'New customer reply'});await second;
  assert.equal(s.state.messages.at(-1).text,'New customer reply');assert.equal(s.state.busy,false);
});
test('old errors after session reset do not appear in another account',async()=>{
  const d=deferred();const s=setup(()=>d.promise);const pending=s.controller.submit('RD-1001');
  s.controller.reset();s.setToken('synthetic-session-2');d.reject(new Error('Old private error'));await pending;
  assert.equal(s.state.errors.at(-1),'');assert.deepEqual(s.state.messages,[]);
});
test('session change without reset also discards the answer',async()=>{
  const d=deferred();const s=setup(()=>d.promise);const pending=s.controller.submit('RD-1001');
  s.setToken('different-token');d.resolve({answer:'Do not display'});await pending;
  assert.equal(s.state.messages.length,1);assert.equal(s.state.successes,0);
});
test('empty or malformed server answers show a recoverable error',async()=>{
  for(const answer of [null,{}, {answer:''}]){
    const s=setup(async()=>answer);assert.equal(await s.controller.submit('RD-1001'),false);
    assert.match(s.state.errors.at(-1),/unexpected response/);assert.equal(s.state.busy,false);
  }
});
