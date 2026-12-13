'use strict';
const $=id=>document.getElementById(id);
const state={token:null,user:null,expiry:null,version:0,offset:0,more:false,listVersion:0,stage:null};
const money=(p,c='GBP')=>new Intl.NumberFormat('en-GB',{style:'currency',currency:c}).format(p/100);
const el=(tag,text,cls)=>{const node=document.createElement(tag);if(text!==undefined)node.textContent=text;if(cls)node.className=cls;return node;};
function notice(text){$('staff-notice').textContent=text;$('staff-notice').hidden=!text;}
function clearSession(){ResolveDeskAuth.clear();state.version++;state.listVersion++;state.token=state.user=null;clearTimeout(state.expiry);controller.reset();$('staff-list').replaceChildren();$('staff-count').textContent='';$('staff-account').textContent='';$('staff-signout').hidden=true;$('staff-workspace').hidden=true;$('staff-login').hidden=false;}
async function api(path,{method='GET',body,privateRequest=true}={}){
 const token=state.token,headers={Accept:'application/json'};
 if(privateRequest){if(!token)throw Error('Sign in required.');headers.Authorization='Bearer '+token;}
 if(body!==undefined)headers['Content-Type']='application/json';
 let response;try{response=await fetch(path,{method,headers,body:body===undefined?undefined:JSON.stringify(body),credentials:'omit',cache:'no-store'});}catch{throw Error('Cannot reach ResolveDesk. Check the server connection.');}
 if(privateRequest&&token!==state.token)throw Error('Session changed.');
 const data=await response.json();
 if(!response.ok){if(privateRequest&&(response.status===401||response.status===403)){clearSession();notice('Staff access ended. Please sign in with an active staff account.');}throw Error(typeof data.detail==='string'?data.detail:'Check your decision and reason.');}
 return data;
}
async function loadQueue(){
 if(controller.isBusy())return;
 const version=state.version,listVersion=++state.listVersion;$('staff-list').replaceChildren();$('staff-list-status').textContent='Loading requests…';$('staff-prev').disabled=$('staff-next').disabled=true;
 try{const data=await api(`/api/staff/proposals?limit=20&offset=${state.offset}&status=${$('staff-queue').value}`);if(version!==state.version||listVersion!==state.listVersion)return;
  state.more=data.has_more;$('staff-count').textContent=String(data.total);$('staff-list-status').textContent=data.proposals.length?'':'No matching requests on this page.';
  for(const p of data.proposals){const b=el('button',undefined,'staff-request');b.type='button';b.append(el('strong',p.order_id+' · '+money(p.amount_pence,p.currency)),el('span','Customer '+p.customer_id),el('span','Submitted '+new Date(p.created_at).toLocaleString('en-GB')));b.addEventListener('click',()=>controller.select(p.proposal_id));$('staff-list').append(b);}
  $('staff-prev').disabled=state.offset===0;$('staff-next').disabled=!data.has_more;
 }catch(e){if(version===state.version&&listVersion===state.listVersion)$('staff-list-status').textContent=e.message;}
}
function facts(pairs){const dl=el('dl',undefined,'staff-facts');for(const [label,value] of pairs)dl.append(el('dt',label),el('dd',String(value??'Not recorded')));return dl;}
const controller=ResolveDeskStaff.createStaffController({
 getToken:()=>state.token,
 request:(id,body,action)=>api('/api/staff/proposals/'+encodeURIComponent(id)+(body?'/'+action:''),{method:body?'POST':'GET',body}),
 view:{
  reset(){state.stage=null;$('staff-execute-review').hidden=true;$('staff-review-title').textContent='Select a request';$('staff-detail').replaceChildren();$('staff-detail-status').textContent='';$('staff-decision-form').hidden=true;$('staff-decision-form').reset();$('staff-confirmation').hidden=true;$('staff-result').textContent='';$('staff-error').textContent='';},
  loading(value){$('staff-detail-status').textContent=value?'Loading request and current order…':'';},
  pending(value){for(const id of ['staff-queue','staff-execute-review','staff-confirm','staff-back','staff-refresh','staff-review-button','staff-decision','staff-reason'])$(id).disabled=value;$('staff-confirm').textContent=value?'Saving…':(state.stage==='approved_not_executed'?'Execute simulated refund':'Confirm decision');},
  error(text){$('staff-error').textContent=text;},
  detail(data){state.stage=data.stage;$('staff-execute-review').hidden=data.stage!=='approved_not_executed';const p=data.proposal;$('staff-review-title').textContent='Review '+p.order_id;
   $('staff-detail').append(facts([['Request ID',p.proposal_id],['Customer',p.customer_id],['Proposed refund',money(p.amount_pence,p.currency)],['Status',data.stage.replaceAll('_',' ')],['Policy',p.policy_version],['Submitted',new Date(p.created_at).toLocaleString('en-GB')]]));
   if(data.order){const o=data.order;$('staff-detail').append(el('h3','Current order'),facts([['Order status',o.order_status],['Delivery',o.delivery_status],['Order total',money(o.total_pence,o.currency)],['Refunded so far',money(o.refunded_pence,o.currency)]]),el('p',o.delivery_note));}
   $('staff-detail').append(el('p','Current assessment: '+data.assessment.reason,'staff-warning'));
   if(data.decision){const d=data.decision;$('staff-detail').append(el('h3','Saved decision'),facts([['Decision',d.decision],['Reviewer ID',d.reviewer_id],['Recorded',new Date(d.decided_at).toLocaleString('en-GB')]]),el('p',d.reason));}
   if(data.execution){const e=data.execution;$('staff-detail').append(el('h3','Simulated refund recorded'),facts([['Execution ID',e.execution_id],['Amount',money(e.amount_pence,e.currency)],['Executor ID',e.executor_id],['Executed',new Date(e.executed_at).toLocaleString('en-GB')]]),el('p','No real money moved.'));}
   for(const issue of data.consistency_issues)$('staff-detail').append(el('p',issue,'error'));
   $('staff-decision-form').hidden=data.stage!=='pending_approval';
  },
  confirmation(proposal,draft){
   const execution=state.stage==='approved_not_executed';
   $('staff-confirmation').hidden=!draft;$('staff-decision-form').hidden=!!draft||state.stage!=='pending_approval';$('staff-execute-review').hidden=!!draft||!execution;
   $('staff-confirm-title').textContent=execution?'Confirm simulated refund':'Confirm your decision';
   $('staff-confirm').textContent=execution?'Execute simulated refund':'Confirm decision';
   $('staff-confirm-warning').textContent=execution?'This cancels the demo order and records its simulated refund. No real money moves.':'Once recorded, this decision cannot be overwritten. Approval does not cancel the order or issue a refund.';
   if(draft)$('staff-confirm-text').textContent=execution?`Cancel demo order ${proposal.order_id} and record ${money(proposal.amount_pence,proposal.currency)} as refunded? Policy: ${proposal.policy_version}.`:`${draft.decision==='approved'?'Approve':'Reject'} ${proposal.order_id} for ${money(proposal.amount_pence,proposal.currency)}?\nReason: ${draft.reason}`;
  },
  failed(){$('staff-decision-form').hidden=true;$('staff-execute-review').hidden=true;},
  saved(result){$('staff-execute-review').hidden=true;$('staff-decision-form').hidden=true;$('staff-review-title').textContent='Decision recorded';$('staff-detail').replaceChildren();const historyButton=el('button','View saved decision','button secondary');historyButton.type='button';historyButton.addEventListener('click',()=>controller.select(result.execution?result.execution.proposal_id:result.proposal_id));$('staff-detail').append(historyButton);$('staff-result').textContent=`Decision recorded: ${result.status}. Reviewer: ${result.reviewer_id}. Recorded: ${new Date(result.decided_at).toLocaleString('en-GB')}. No refund was executed.\nReason: ${result.reason}`;
   if(result.status==='approved' && !result.execution){
    $('staff-result').textContent+='\nNext: select “View saved decision”, then “Review simulated refund” to check the amount before confirming.';
   }
   if(result.execution){const e=result.execution;$('staff-review-title').textContent='Simulation recorded';$('staff-result').textContent=`${result.executed_now?'Simulated refund completed.':'This simulated refund was already completed. No duplicate was created.'} Order: ${e.order_id}. Amount: ${money(e.amount_pence,e.currency)}. Execution ID: ${e.execution_id}. Executor: ${e.executor_id}. Recorded: ${new Date(e.executed_at).toLocaleString('en-GB')}. No real money moved.`;}
   // Remove the decided row by reloading once the controller releases its busy flag.
   queueMicrotask(()=>{state.offset=0;loadQueue();});
  }
 }
});
$('staff-login-form').addEventListener('submit',async event=>{event.preventDefault();$('staff-login-button').disabled=true;$('staff-login-error').textContent='';
 try{const data=await api('/api/auth/login',{method:'POST',privateRequest:false,body:{username:$('staff-username').value.trim(),password:$('staff-password').value}});
  state.token=data.access_token;state.user=data.user;
  if(data.user.role!=='staff'){ResolveDeskAuth.save(data);location.replace('/#orders');return;}
  ResolveDeskAuth.save(data);state.version++;state.offset=0;state.expiry=setTimeout(()=>{clearSession();notice('Your session expired. Please sign in again.');},data.expires_in*1000);$('staff-account').textContent=data.user.username;$('staff-signout').hidden=false;$('staff-login').hidden=true;$('staff-workspace').hidden=false;notice('');await loadQueue();
 }catch(e){$('staff-login-error').textContent=e.message;}finally{$('staff-password').value='';$('staff-login-button').disabled=false;}});
$('staff-signout').addEventListener('click',async()=>{$('staff-signout').disabled=true;try{await api('/api/auth/logout',{method:'POST'});clearSession();notice('Signed out.');}catch(e){notice(e.message);}finally{$('staff-signout').disabled=false;}});
$('staff-decision-form').addEventListener('submit',e=>{e.preventDefault();controller.review($('staff-decision').value,$('staff-reason').value);});
$('staff-confirm').addEventListener('click',()=>controller.confirm());$('staff-back').addEventListener('click',()=>controller.back());
$('staff-refresh').addEventListener('click',()=>{controller.reset();state.offset=0;loadQueue();});
$('staff-prev').addEventListener('click',()=>{if(controller.isBusy())return;state.offset=Math.max(0,state.offset-20);loadQueue();});$('staff-next').addEventListener('click',()=>{if(controller.isBusy())return;state.offset+=20;loadQueue();});

$('staff-execute-review').addEventListener('click',()=>controller.reviewExecution());
$('staff-queue').addEventListener('change',()=>{controller.reset();state.offset=0;loadQueue();});

$('staff-login-button').disabled=true;
(async()=>{try{const data=await ResolveDeskAuth.restore();if(!data)return;if(data.user.role!=='staff'){location.replace('/#orders');return;}state.token=data.access_token;state.user=data.user;state.expiry=setTimeout(()=>{clearSession();notice('Your session expired. Please sign in again.');},data.expires_in*1000);$('staff-account').textContent=data.user.username;$('staff-signout').hidden=false;$('staff-login').hidden=true;$('staff-workspace').hidden=false;await loadQueue();}catch(e){notice(e.message);}finally{$('staff-login-button').disabled=false;}})();
