// Global UI interactions: accessible mobile drawer, Escape key, scroll lock, alert dismissal
document.addEventListener('DOMContentLoaded', () => {
  const sidebar = document.getElementById('app-sidebar');
  const backdrop = document.getElementById('sidebar-backdrop');
  const openBtn = document.getElementById('sidebar-open-btn');
  const closeBtn = document.getElementById('sidebar-close-btn');

  function isMobileViewport() {
    return window.innerWidth < 1024;
  }

  function openSidebar() {
    if (!sidebar || !backdrop) return;
    sidebar.classList.remove('sidebar-closed');
    backdrop.classList.remove('hidden');
    document.body.classList.add('drawer-open');
    if (openBtn) openBtn.setAttribute('aria-expanded', 'true');
    sidebar.setAttribute('aria-hidden', 'false');
    if (closeBtn) closeBtn.focus();
  }

  function closeSidebar(restoreFocus = false) {
    if (!sidebar || !backdrop) return;
    sidebar.classList.add('sidebar-closed');
    backdrop.classList.add('hidden');
    document.body.classList.remove('drawer-open');
    if (openBtn) openBtn.setAttribute('aria-expanded', 'false');
    if (isMobileViewport()) {
      sidebar.setAttribute('aria-hidden', 'true');
    } else {
      sidebar.removeAttribute('aria-hidden');
    }
    if (restoreFocus && openBtn) openBtn.focus();
  }

  if (openBtn) openBtn.addEventListener('click', openSidebar);
  if (closeBtn) closeBtn.addEventListener('click', () => closeSidebar(true));
  if (backdrop) backdrop.addEventListener('click', () => closeSidebar(true));

  if (sidebar) {
    sidebar.querySelectorAll('nav a').forEach((link) => {
      link.addEventListener('click', () => {
        if (isMobileViewport()) closeSidebar(false);
      });
    });
  }

  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && sidebar && !sidebar.classList.contains('sidebar-closed') && isMobileViewport()) {
      closeSidebar(true);
    }
  });

  window.addEventListener('resize', () => {
    if (!isMobileViewport() && sidebar && backdrop) {
      backdrop.classList.add('hidden');
      document.body.classList.remove('drawer-open');
      sidebar.removeAttribute('aria-hidden');
    }
  });

  document.querySelectorAll('[data-dismiss-alert]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const alertEl = btn.closest('[data-alert]');
      if (alertEl) alertEl.remove();
    });
  });

  // Prevent accidental duplicate form submissions on submit
  document.querySelectorAll('form').forEach((form) => {
    form.addEventListener('submit', () => {
      const submitBtns = form.querySelectorAll('button[type="submit"]');
      setTimeout(() => {
        submitBtns.forEach((b) => { b.disabled = true; });
      }, 0);
    });
  });
});
