/* Public portfolio controls. No passwords or model keys are exposed to the browser. */
'use strict';
(() => {
  const originalFetch = window.fetch.bind(window);
  const key = 'resolvedesk.demo.workspace';
  let enabled = false;
  let workspace = sessionStorage.getItem(key);
  let info;
  const ready = originalFetch('/api/demo/meta', {cache: 'no-store'})
    .then(r => r.ok ? r.json() : {public_demo: false})
    .then(async meta => {
      if (!meta.public_demo) return;
      enabled = true; info = meta;
      if (!workspace) {
        const r = await originalFetch('/api/demo/start', {method: 'POST'});
        const data = await r.json();
        if (!r.ok) throw Error(data.detail || 'The demo is busy. Please reload shortly.');
        workspace = data.workspace; sessionStorage.setItem(key, workspace);
      }
    });
  window.fetch = async (input, options = {}) => {
    const url = new URL(input instanceof Request ? input.url : input, location.href);
    if (url.origin === location.origin && url.pathname.startsWith('/api/') && !url.pathname.startsWith('/api/demo/')) {
      await ready;
      if (enabled) {
        const headers = new Headers(options.headers || (input instanceof Request ? input.headers : undefined));
        headers.set('X-Demo-Workspace', workspace);
        options = {...options, headers};
      }
    }
    return originalFetch(input, options);
  };
  function toolbar(error) {
    const panel = document.createElement('section'); panel.className = 'demo-toolbar';
    panel.setAttribute('aria-label', 'Public demo controls');
    const title = document.createElement('strong'); title.textContent = 'Try ResolveDesk';
    const details = document.createElement('p');
    details.textContent = 'Shop as a customer, ask about a product you ordered, then switch to staff to review a refund request. Your demo resets after an hour or if the server restarts. Use fictional details only.';
    const status = document.createElement('p'); status.setAttribute('role', 'status');
    status.textContent = error || (info.ai_available ? 'Support questions go to Groq (GPT-OSS 20B). AI replies may pause if the demo reaches its free usage limit.' : 'AI replies are unavailable. You can still explore orders, refunds and support cases.');
    const controls = document.createElement('div');
    for (const [label, role, target] of [['Try customer', 'customer', '/#orders'], ['Try staff', 'staff', '/staff']]) {
      const button = document.createElement('button'); button.textContent = label; button.disabled = Boolean(error);
      if (role === 'customer') button.id = 'try-customer';
      button.addEventListener('click', async () => {
        for (const b of controls.querySelectorAll('button')) b.disabled = true;
        status.textContent = 'Opening your demo role…';
        try {
          const response = await originalFetch('/api/demo/role', {method: 'POST', headers: {'Content-Type': 'application/json', 'X-Demo-Workspace': workspace}, body: JSON.stringify({role})});
          const data = await response.json();
          if (!response.ok) throw Error(data.detail || 'Could not open this role.');
          ResolveDeskAuth.save(data);
          location.assign(role === 'customer' && location.hash === '#cart' ? '/#cart' : target);
          if (location.pathname === '/' && role === 'customer') location.reload();
        } catch (e) {
          status.textContent = e.message;
          for (const b of controls.querySelectorAll('button')) b.disabled = false;
        }
      });
      controls.append(button);
    }
    const reset = document.createElement('button'); reset.textContent = 'Start a fresh demo';
    reset.addEventListener('click', () => {
      if (!window.confirm('Start a fresh workspace? Your current demo progress will no longer be accessible in this tab.')) return;
      sessionStorage.removeItem("resolvedesk.cart"); sessionStorage.removeItem(key); ResolveDeskAuth.clear();
      if (location.pathname === '/') {
        history.replaceState(null, '', '/');
        location.reload();
      } else location.replace('/');
    });
    controls.append(reset);
    panel.append(title, details, controls, status);
    document.querySelector('main').prepend(panel);
    document.body.classList.add('public-demo');
    for (const selector of ['#login-form', '#staff-login-form', '#login']) {
      const form = document.querySelector(selector);
      if (form) { const hint = document.createElement('p'); hint.textContent = 'Use Try customer or Try staff above. No account or password is needed.'; form.before(hint); }
    }
    for (const el of document.querySelectorAll('.sidebar-note')) el.textContent = 'Public demonstration · No real payments';
    const badge = document.querySelector('#support-view .badge'); if (badge) badge.textContent = 'Hosted AI demo';
  }
  ready.then(() => { if (enabled) toolbar(); }).catch(e => toolbar(e.message));
})();
