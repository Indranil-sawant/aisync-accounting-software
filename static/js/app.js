// Global UI interactions: mobile sidebar toggle & alert dismissal
document.addEventListener('DOMContentLoaded', () => {
  const sidebar = document.getElementById('app-sidebar');
  const backdrop = document.getElementById('sidebar-backdrop');
  const openBtn = document.getElementById('sidebar-open-btn');
  const closeBtn = document.getElementById('sidebar-close-btn');

  function openSidebar() {
    if (sidebar && backdrop) {
      sidebar.classList.remove('sidebar-closed');
      backdrop.classList.remove('hidden');
    }
  }

  function closeSidebar() {
    if (sidebar && backdrop) {
      sidebar.classList.add('sidebar-closed');
      backdrop.classList.add('hidden');
    }
  }

  if (openBtn) openBtn.addEventListener('click', openSidebar);
  if (closeBtn) closeBtn.addEventListener('click', closeSidebar);
  if (backdrop) backdrop.addEventListener('click', closeSidebar);

  document.querySelectorAll('[data-dismiss-alert]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const alertEl = btn.closest('[data-alert]');
      if (alertEl) alertEl.remove();
    });
  });
});
