const {test}=require('node:test');
const assert=require('node:assert/strict');
const {createAuthSession}=require('../static/auth-session.js');
function memory(){const map=new Map();return {getItem:k=>map.get(k)||null,setItem:(k,v)=>map.set(k,v),removeItem:k=>map.delete(k)};}
const reply=(status,user)=>({status,ok:status===200,json:async()=>user});
test('navigation and refresh restore the token but reload role from server',async()=>{
 const storage=memory();let time=1000;const a=createAuthSession(storage,()=>{},()=>time);
 a.save({access_token:'example',expires_in:60,user:{role:'staff'}});
 const b=createAuthSession(storage,async(url,options)=>{assert.equal(url,'/api/auth/me');assert.equal(options.headers.Authorization,'Bearer example');return reply(200,{role:'customer',username:'customer1'});},()=>time);
 time=11000;const data=await b.restore();assert.equal(data.user.role,'customer');assert.equal(data.expires_in,50);assert.equal(b.read().user,undefined);
});
test('expiry clears saved session without contacting server',async()=>{const storage=memory();let time=0;const a=createAuthSession(storage,()=>{throw Error('must not fetch');},()=>time);a.save({access_token:'example',expires_in:1});time=1000;assert.equal(await a.restore(),null);assert.equal(a.read(),null);});
test('revoked sessions clear after server rejection',async()=>{const a=createAuthSession(memory(),async()=>reply(401),()=>0);a.save({access_token:'example',expires_in:60});assert.equal(await a.restore(),null);assert.equal(a.read(),null);});
test('logout on another page sharing the tab invalidates restoration',async()=>{const storage=memory();let finish;const a=createAuthSession(storage,()=>new Promise(r=>finish=r),()=>0);a.save({access_token:'example',expires_in:60});const pending=a.restore();createAuthSession(storage,()=>{},()=>0).clear();finish(reply(200,{role:'staff'}));assert.equal(await pending,null);});
test('network failure does not discard a still-valid session',async()=>{const a=createAuthSession(memory(),async()=>{throw Error('offline');},()=>0);a.save({access_token:'example',expires_in:60});await assert.rejects(a.restore(),/offline/);assert.ok(a.read());});
test('invalid saved data is discarded',async()=>{const storage=memory();storage.setItem('resolvedesk.session.v1','invalid');const a=createAuthSession(storage,()=>{});assert.equal(await a.restore(),null);});
test('a new login while restoring cannot publish the previous account',async()=>{let finish;const a=createAuthSession(memory(),()=>new Promise(r=>finish=r),()=>0);a.save({access_token:'old',expires_in:60});const pending=a.restore();a.save({access_token:'new',expires_in:60});finish(reply(200,{username:'old'}));assert.equal(await pending,null);assert.equal(a.read().token,'new');});
