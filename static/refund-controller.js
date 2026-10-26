/* Separate assessment and explicit confirmation; never submits automatically. */
(function(root){
'use strict';
function createRefundController({request,getToken,view}) {
 let generation=0, busy=false, quote=null;
 function reset(){generation++;busy=false;quote=null;view.reset();view.pending(false);}
 async function run(action){
  if(busy||!getToken())return false;
  const stamp=generation,token=getToken();busy=true;view.pending(true);view.error('');
  try {await action(()=>stamp===generation&&token===getToken());return true;}
  catch(e){if(stamp===generation&&token===getToken())view.error(e.message||'Please try again.');return false;}
  finally{if(stamp===generation){busy=false;view.pending(false);}}
 }
 function assess(raw){
  if(busy)return Promise.resolve(false);
  const id=raw.trim().toUpperCase();quote=null;view.quote(null);
  if(!/^RD-[0-9]{4}$/.test(id)){view.error('Enter an order number such as RD-1005.');return Promise.resolve(false);}
  return run(async current=>{
   const data=await request(id);
   if(!current())return;
   if(data.decision==='eligible_for_proposal' && Number.isInteger(data.proposed_amount_pence) && data.proposed_amount_pence>0){
    quote={order_id:id,amount_pence:data.proposed_amount_pence,currency:data.currency,policy_version:data.policy_version};view.quote(quote);
   } else view.result(data.reason+' No request has been submitted.');
  });
 }
 function confirm(){
  if(!quote)return Promise.resolve(false);
  const saved={...quote};
  return run(async current=>{
   const {order_id,...terms}=saved;
   const data=await request(order_id,{...terms,confirmed:true});
   if(!current())return;
   quote=null;view.quote(null);
   view.result((data.created?'Request submitted: ':'Existing pending request: ')+data.proposal.proposal_id+'. Awaiting staff approval. Your order has not been cancelled and no refund has been issued by this submission.');
  });
 }
 return {reset,assess,confirm,isBusy:()=>busy};
}
if(typeof module!=='undefined'&&module.exports)module.exports={createRefundController};else root.ResolveDeskRefund={createRefundController};
})(typeof globalThis!=='undefined'?globalThis:this);
