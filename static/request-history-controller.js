(function(root){'use strict';
function createHistoryController({request,getToken,view,pageSize=20}){
 let generation=0,offset=0,more=false,busy=false;
 function reset(){generation++;offset=0;more=false;busy=false;view.clear();view.pending(false);}
 async function load(target=0){
  const token=getToken(),g=++generation;
  if(!token){reset();return;}
  busy=true;view.clear();view.pending(true);
  try{const data=await request(pageSize,target);if(g!==generation||token!==getToken())return;
   offset=target;more=data.has_more;view.render(data,offset,pageSize);
  }catch(e){if(g===generation&&token===getToken())view.error(e.message);}
  finally{if(g===generation&&token===getToken()){busy=false;view.pending(false);}}
 }
 return {reset,refresh:()=>load(0),next:()=>{if(!busy&&more)return load(offset+pageSize);},previous:()=>{if(!busy&&offset>0)return load(Math.max(0,offset-pageSize));}};
}
if(typeof module!=='undefined'&&module.exports)module.exports={createHistoryController};else root.ResolveDeskRequestHistory={createHistoryController};
})(typeof globalThis!=='undefined'?globalThis:this);
