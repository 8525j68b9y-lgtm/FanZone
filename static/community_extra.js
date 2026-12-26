
(function() {
  const token = () => localStorage.getItem('token') || localStorage.getItem('access_token');

  async function initStreak() {
    const t = token();
    if (!t) return;
    try {
      const r = await fetch('/api/streak/me', {headers: {'Authorization': 'Bearer ' + t}});
      if (!r.ok) return;
      const data = await r.json();
      const el = document.createElement('div');
      el.id = 'fz-streak-badge';
      el.style.cssText = 'position:fixed;left:18px;bottom:18px;z-index:9000;background:#121824;color:#e6edf7;border:1px solid #2a364d;border-radius:10px;padding:6px 10px;font-size:12px;';
      el.textContent = `🔥 Серия: ${data.current_streak} дн. · ⭐ ${data.reputation}`;
      document.body.appendChild(el);
    } catch (_) {}
  }

  window.addEventListener('load', () => setTimeout(initStreak, 1000));
})();
