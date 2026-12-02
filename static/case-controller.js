/* Session-bound requests: a previous account's response must never reach the view. */
(function(root) {
  function createCaseSession(fetcher, expired) {
    let token = null, generation = 0;
    function reset(value = null) { token = value; generation++; }
    async function request(url, body) {
      const captured = generation, auth = token;
      if (!auth) throw new Error('Please sign in.');
      const response = await fetcher(url, {method:body ? 'POST':'GET',cache:'no-store',credentials:'omit',
        headers:{Authorization:'Bearer '+auth,'Content-Type':'application/json'},
        ...(body ? {body:JSON.stringify(body)} : {})});
      const data = await response.json();
      if (captured !== generation) return null;
      if (response.status === 401) { reset(); expired(); return null; }
      if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Please check the form and try again.');
      return data;
    }
    return {reset,request};
  }
  if (typeof module !== 'undefined') module.exports={createCaseSession};
  else root.createCaseSession=createCaseSession;
})(typeof window !== 'undefined' ? window : globalThis);
