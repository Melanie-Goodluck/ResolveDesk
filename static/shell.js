/* Navigation presentation only; authentication stays in the existing controllers. */
'use strict';
(() => {
  const toggle = document.getElementById('menu-toggle');
  const sidebar = document.getElementById('app-sidebar');
  function close(returnFocus = false) {
    toggle.setAttribute('aria-expanded', 'false');
    document.body.classList.remove('menu-open');
    if (returnFocus) toggle.focus();
  }
  toggle.addEventListener('click', () => {
    const open = toggle.getAttribute('aria-expanded') !== 'true';
    toggle.setAttribute('aria-expanded', String(open));
    document.body.classList.toggle('menu-open', open);
  });
  sidebar.addEventListener('click', event => { if (event.target.closest('a, button')) close(); });
  document.addEventListener('keydown', event => { if (event.key === 'Escape') close(true); });
  const sync = () => sidebar.querySelectorAll('nav a').forEach(link => {
    if (link.classList.contains('active')) link.setAttribute('aria-current', 'page');
    else link.removeAttribute('aria-current');
  });
  new MutationObserver(sync).observe(sidebar, {subtree:true,attributes:true,attributeFilter:['class']});
  window.addEventListener('hashchange', () => close());
  window.matchMedia('(min-width: 981px)').addEventListener('change', () => close());
  sync();
})();
