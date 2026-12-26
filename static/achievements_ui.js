
(function() {
  const token = () => localStorage.getItem('token') || localStorage.getItem('access_token');

  async function api(url) {
    const t = token();
    const headers = {'Content-Type': 'application/json'};
    if (t) headers['Authorization'] = 'Bearer ' + t;
    const r = await fetch(url, {headers});
    if (!r.ok) throw new Error('API ' + r.status);
    return r.json();
  }

  async function renderAchievements(container) {
    if (container.dataset.fzAchReady) return;
    container.dataset.fzAchReady = '1';

    const section = document.createElement('div');
    section.className = 'fz-ach-section';
    section.innerHTML = `
      <div class="fz-ach-title">🏆 Достижения</div>
      <div class="fz-ach-progress">
        <div class="fz-ach-bar"><div class="fz-ach-bar-fill" id="fz-ach-fill" style="width:0%"></div></div>
        <span class="fz-ach-pct" id="fz-ach-pct">0 / 0</span>
      </div>
      <div class="fz-ach-grid" id="fz-ach-grid">
        <div class="fz-ach-desc">Загрузка...</div>
      </div>
    `;
    container.appendChild(section);

    try {
      const [all, mine] = await Promise.all([
        api('/api/achievements'),
        token() ? api('/api/achievements/me').catch(() => []) : Promise.resolve([])
      ]);
      const mineCodes = new Set((mine || []).map(a => a.code));
      const grid = section.querySelector('#fz-ach-grid');
      grid.innerHTML = all.map(a => {
        const unlocked = mineCodes.has(a.code);
        return `
          <div class="fz-ach-tile ${unlocked ? 'unlocked' : 'locked'}">
            <div class="fz-ach-icon">${a.icon || '🏆'}</div>
            <div class="fz-ach-name">${a.name || a.code}</div>
            <div class="fz-ach-desc">${a.description || ''}</div>
          </div>
        `;
      }).join('');
      const pct = all.length ? Math.round((mineCodes.size / all.length) * 100) : 0;
      section.querySelector('#fz-ach-fill').style.width = pct + '%';
      section.querySelector('#fz-ach-pct').textContent = `${mineCodes.size} / ${all.length}`;
    } catch (e) {
      section.querySelector('#fz-ach-grid').innerHTML =
        '<div class="fz-ach-desc">Не удалось загрузить достижения</div>';
    }
  }

  function attachToProfile() {
    const profile = document.querySelector('#profile, .profile, [data-tab="profile"], .profile-page, .user-profile');
    if (!profile) return;
    if (profile.querySelector('.fz-ach-section')) return;
    renderAchievements(profile);
  }

  const obs = new MutationObserver(() => attachToProfile());
  obs.observe(document.body, {childList: true, subtree: true});
  window.addEventListener('load', () => setTimeout(attachToProfile, 800));
})();
