(function(root){'use strict';
function createStaffController({request,getToken,view}){
 let generation=0,selected=null,draft=null,busy=false;
 const current=(g,t)=>g===generation&&t===getToken();
 function reset(){generation++;selected=draft=null;busy=false;view.reset();view.pending(false);}
 async function select(id){
  if(busy)return;
  const g=++generation,t=getToken();selected=draft=null;view.reset();
  if(!t)return;
  view.loading(true);
  try{const data=await request(id);if(!current(g,t))return;selected=data;view.detail(data);}
  catch(e){if(current(g,t))view.error(e.message);}
  finally{if(current(g,t))view.loading(false);}
 }
 function review(decision,reason){
  if(busy||!selected||selected.stage!=='pending_approval')return false;
  reason=reason.trim();
  if(!['approved','rejected'].includes(decision)||!reason||reason.length>1000){view.error('Choose a decision and enter a reason of 1–1,000 characters.');return false;}
  draft={decision,reason,confirmed:true};view.error('');view.confirmation(selected.proposal,draft);return true;
 }
 function back(){if(!busy){draft=null;view.confirmation(null,null);}}
 async function confirm(){
  if(busy||!draft||!selected||!getToken())return false;
  const g=generation,t=getToken(),id=selected.proposal.proposal_id,body={...draft};busy=true;view.pending(true);view.error('');
  try{const result=await request(id,body);if(!current(g,t))return false;
   draft=null;selected=null;view.confirmation(null,null);view.saved(result);return true;
  }catch(e){if(current(g,t)){draft=null;selected=null;view.confirmation(null,null);view.failed();view.error(e.message+' Reload the request before making another decision.');}return false;}
  finally{if(current(g,t)){busy=false;view.pending(false);}}
 }
 return {reset,select,review,back,confirm,isBusy:()=>busy};
}
if(typeof module!=='undefined'&&module.exports)module.exports={createStaffController};else root.ResolveDeskStaff={createStaffController};
})(typeof globalThis!=='undefined'?globalThis:this);
