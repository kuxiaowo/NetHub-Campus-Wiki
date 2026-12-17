// Keep the navigation and the links page in sync, including restored browser tabs.
(() => {
  const nav = document.querySelector('.nav-links a[href="/links.html"]');
  const list = document.querySelector('.friend-links-list');
  const status = document.getElementById('linkPageStatus');
  let loading = false;

  async function refresh() {
    if (loading) return;
    loading = true;
    try {
      const { visible } = await request('/friend-links', { cache: 'no-store' });
      nav.hidden = !visible.length;
      if (!list) return;
      list.querySelectorAll('[data-friend-link]').forEach(card => {
        card.hidden = !visible.includes(card.dataset.friendLink);
      });
      list.hidden = !visible.length;
      setUiText(status, () => tr(visible.length ? '校园工具与合作伙伴。' : '友链暂未开放。'));
    } catch {
      nav.hidden = true;
      if (list) {
        list.hidden = true;
        setUiText(status, () => tr('友链加载失败，请刷新重试。'));
      }
    } finally {
      loading = false;
    }
  }

  refresh();
  window.addEventListener('pageshow', event => { if (event.persisted) refresh(); });
  document.addEventListener('visibilitychange', () => { if (!document.hidden) refresh(); });
})();
