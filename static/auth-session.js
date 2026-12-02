/* One bearer session per browser tab. Never store passwords or trust saved roles. */
(function(root){
 'use strict';
 function createAuthSession(storage, fetcher, now=Date.now){
  const key='resolvedesk.session.v1';
  function clear(){storage.removeItem(key);}
  function read(){try{const s=JSON.parse(storage.getItem(key));if(s&&typeof s.token==='string'&&s.token&&Number.isFinite(s.expiresAt)&&s.expiresAt>now())return s;}catch{}clear();return null;}
  function save(data){if(typeof data.access_token!=='string'||!Number.isFinite(data.expires_in)||data.expires_in<=0)throw Error('Invalid sign-in response.');storage.setItem(key,JSON.stringify({token:data.access_token,expiresAt:now()+data.expires_in*1000}));}
  async function restore(){const s=read();if(!s)return null;
   const response=await fetcher('/api/auth/me',{headers:{Authorization:'Bearer '+s.token},credentials:'omit',cache:'no-store'});
   if(read()?.token!==s.token)return null;
   if(response.status===401){clear();return null;}
   if(!response.ok)throw Error('Cannot restore your session. Please reload and try again.');
   const user=await response.json();if(read()?.token!==s.token)return null;return {access_token:s.token,user,expires_in:Math.max(0,(s.expiresAt-now())/1000)};
  }
  return {read,save,clear,restore};
 }
 if(typeof module!=='undefined')module.exports={createAuthSession};
 else {root.ResolveDeskAuth=createAuthSession(root.sessionStorage,root.fetch.bind(root));root.addEventListener('pageshow',event=>{if(event.persisted)root.location.reload();});}
})(typeof window!=='undefined'?window:globalThis);
