'use strict';
const byId=id=>document.getElementById(id);
let user=null, epoch=0, listVersion=0, offset=0, more=false, expiry=null, submissionKey=null, submissionPayload=null;
const session=createCaseSession(window.fetch.bind(window),()=>clear('Your session expired. Please sign in again.'));
function notice(text){byId('notice').textContent=text;}
function clear(message=''){
  epoch++;listVersion++;user=null;offset=0;session.reset();clearTimeout(expiry);
  submissionKey=null;submissionPayload=null;
  byId('login').hidden=false;byId('workspace').hidden=true;byId('signout').hidden=true;
  byId('case-list').replaceChildren();byId('identity').textContent='';byId('submission').reset();notice(message);
}
function element(tag,text){const node=document.createElement(tag);node.textContent=text;return node;}
function date(value){return new Date(value).toLocaleString();}
async function load(){
  const version=++listVersion, current=epoch;
  byId('previous').disabled=true;byId('next').disabled=true;
  const url=user.role==='staff'?'/api/staff/cases?status='+byId('filter').value:'/api/support/cases?';
  try{
    const data=await session.request(url+(url.endsWith('?')?'':'&')+'limit=20&offset='+offset);
    if(!data || current!==epoch || version!==listVersion)return;
    byId('case-list').replaceChildren();more=data.has_more;
    byId('page').textContent=data.total?`${offset+1}–${offset+data.cases.length} of ${data.total}`:'No cases';
    for(const item of data.cases){
      const card=element('article','');card.className='case-card';
      card.append(element('h3',item.order_id+' · '+(item.status==='open'?'Awaiting staff assessment':'Staff response recorded')),
        element('p','Case '+item.case_id+' · Submitted '+date(item.created_at)),element('p',item.message));
      if(user.role==='staff')card.append(element('p','Customer: '+item.customer_id));
      if(item.reply)card.append(element('h4','Staff reply'),element('p',item.reply),element('p','Resolved '+date(item.resolved_at)));
      if(user.role==='staff' && item.status==='open'){
        const form=document.createElement('form'),label=element('label','Reply to the customer');
        const input=document.createElement('textarea');input.required=true;input.maxLength=2000;input.rows=4;label.append(input);
        const confirmLabel=element('label',''),confirm=document.createElement('input');confirm.type='checkbox';confirm.required=true;
        confirmLabel.append(confirm,document.createTextNode(' Publish this reply and resolve the case. The reply cannot be edited.'));
        const button=element('button','Send reply and resolve');
        form.append(label,element('p','Do not claim a refund or cancellation was performed here. These require the separate refund workflow.'),confirmLabel,button);
        form.onsubmit=async event=>{event.preventDefault();button.disabled=true;const saved=epoch;
          try{const result=await session.request('/api/staff/cases/'+encodeURIComponent(item.case_id)+'/resolve',{reply:input.value,confirmed:confirm.checked});
            if(result && saved===epoch){notice('Reply saved. No refund was executed.');await load();}}
          catch(error){if(saved===epoch)notice(error.message);}finally{button.disabled=false;}};
        card.append(form);
      }
      byId('case-list').append(card);
    }
    byId('previous').disabled=offset===0;byId('next').disabled=!more;
  }catch(error){if(current===epoch && version===listVersion)notice(error.message);}
}
byId('login').onsubmit=async event=>{
  event.preventDefault();const form=event.currentTarget,button=form.querySelector('button'),current=++epoch;
  button.disabled=true;notice('Signing in…');
  try{
    const response=await fetch('/api/auth/login',{method:'POST',credentials:'omit',cache:'no-store',headers:{'Content-Type':'application/json'},body:JSON.stringify({username:form.username.value,password:form.password.value})});
    const data=await response.json();if(current!==epoch)return;
    if(!response.ok)throw new Error(typeof data.detail==='string'?data.detail:'Sign-in failed.');
    session.reset(data.access_token);
    user=await session.request('/api/auth/me');if(!user || current!==epoch)return;
    byId('login').hidden=true;byId('workspace').hidden=false;byId('signout').hidden=false;
    byId('submission').hidden=user.role!=='customer';byId('filter-wrap').hidden=user.role!=='staff';
    byId('list-title').textContent=user.role==='staff'?'Staff assessment queue':'My cases';
    byId('identity').textContent='Signed in as '+user.username;form.reset();notice('');
    expiry=setTimeout(()=>clear('Your session expired. Please sign in again.'),data.expires_in*1000);
    await load();
  }catch(error){if(current===epoch)clear(error.message);}finally{button.disabled=false;}
};
byId('signout').onclick=()=>{session.request('/api/auth/logout',{}).catch(()=>{});clear('Signed out.');};
byId('submission').onsubmit=async event=>{
  event.preventDefault();const form=event.currentTarget,button=form.querySelector('button'),current=epoch;
  const body={order_id:form.order_id.value,message:form.message.value,confirmed:form.confirmed.checked};
  const payload=JSON.stringify(body);
  if(payload!==submissionPayload){submissionKey=crypto.randomUUID();submissionPayload=payload;}
  button.disabled=true;
  try{const result=await session.request('/api/support/cases',{...body,request_id:submissionKey});
    if(result && current===epoch){notice(result.created?'Case submitted to the staff queue. No refund has been approved.':'Your existing case is shown below. No duplicate case was created.');
      form.reset();submissionPayload=null;submissionKey=null;offset=0;await load();}}
  catch(error){if(current===epoch)notice(error.message);}finally{button.disabled=false;}
};
byId('refresh').onclick=()=>load();byId('filter').onchange=()=>{offset=0;load();};
byId('previous').onclick=()=>{offset=Math.max(0,offset-20);load();};byId('next').onclick=()=>{if(more){offset+=20;load();}};
