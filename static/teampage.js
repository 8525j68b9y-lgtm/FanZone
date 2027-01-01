async function openTeamPage(teamName) {
    document.querySelectorAll('[id^="tab-"]').forEach(el => el.classList.add('hidden'));
    let teamContainer = document.getElementById('tab-team');
    if (!teamContainer) {
        teamContainer = document.createElement('div');
        teamContainer.id = 'tab-team';
        teamContainer.className = 'tab-content';
        const mainEl = document.querySelector('main') || document.body;
        mainEl.appendChild(teamContainer);
    }
    teamContainer.classList.remove('hidden');
    teamContainer.innerHTML = '<div style="padding:40px; text-align:center;">Загрузка данных команды...</div>';
    await loadTeamPage(teamName);
}

async function loadTeamPage(teamName) {
    const container = document.getElementById('tab-team');
    try {
        const res = await api(`/api/team/${encodeURIComponent(teamName)}`);
        if (!res.ok) throw new Error('Команда не найдена');
        const data = await res.json();
        
        const formHtml = data.form.map(r => {
            const color = r === 'W' ? '#4caf50' : r === 'D' ? '#ff9800' : '#f44336';
            return `<span style="display:inline-block; width:28px; height:28px; line-height:28px; text-align:center; border-radius:6px; background:${color}; color:white; margin-right:6px; font-weight:bold; font-size:14px;">${r}</span>`;
        }).join('') || '<span style="color:#888;">Нет данных</span>';

        const recentHtml = data.recent_matches.map(m => `
            <div class="team-match-row" data-match-id="${m.id}">
                <span class="match-date">${m.date ? new Date(m.date).toLocaleDateString('ru-RU') : 'TBA'}</span>
                <span class="match-teams">${escapeHtml(m.home_team)} <b>${m.home_score ?? '-'} : ${m.away_score ?? '-'}</b> ${escapeHtml(m.away_team)}</span>
            </div>
        `).join('') || '<div style="padding:16px; color:#888;">Нет сыгранных матчей</div>';

        const upcomingHtml = data.upcoming_matches.map(m => `
            <div class="team-match-row" data-match-id="${m.id}">
                <span class="match-date">${m.date ? new Date(m.date).toLocaleDateString('ru-RU') : 'TBA'}</span>
                <span class="match-teams">${escapeHtml(m.home_team)} vs ${escapeHtml(m.away_team)}</span>
            </div>
        `).join('') || '<div style="padding:16px; color:#888;">Нет предстоящих матчей</div>';

        container.innerHTML = `
            <div class="team-header">
                <button onclick="closeTeamPage()" class="btn-back" aria-label="Вернуться к списку матчей">← Назад к матчам</button>
                <div class="team-title">
                    ${data.logo ? `<img src="${data.logo}" alt="${escapeHtml(data.name)}" class="team-logo-large">` : '<div class="team-logo-placeholder">⚽</div>'}
                    <h2>${escapeHtml(data.name)}</h2>
                </div>
            </div>
            <div class="team-stats-grid">
                <div class="stat-box"><div class="stat-value">${data.stats.played}</div><div class="stat-label">Матчей</div></div>
                <div class="stat-box"><div class="stat-value">${data.stats.wins}</div><div class="stat-label">Побед</div></div>
                <div class="stat-box"><div class="stat-value">${data.stats.goals_for}</div><div class="stat-label">Забито</div></div>
                <div class="stat-box"><div class="stat-value">${data.stats.goals_against}</div><div class="stat-label">Пропущено</div></div>
            </div>
            <div class="team-section"><h3>Форма (последние 5)</h3><div class="team-form">${formHtml}</div></div>
            <div class="team-section"><h3>Последние матчи</h3><div class="team-match-list" id="recent-list">${recentHtml}</div></div>
            <div class="team-section"><h3>Ближайшие матчи</h3><div class="team-match-list" id="upcoming-list">${upcomingHtml}</div></div>
        `;
        
        container.querySelectorAll('.team-match-row').forEach(row => {
            row.onclick = () => {
                const matchId = Number(row.dataset.matchId);
                closeTeamPage();
                setTimeout(() => {
                    const card = document.querySelector(`.match-card[data-id="${matchId}"]`);
                    if (card) card.click();
                }, 100);
            };
        });
    } catch (err) {
        container.innerHTML = `<div style="padding:40px; text-align:center; color:#f44336;">Ошибка загрузки: ${escapeHtml(err.message)}</div>`;
    }
}

function closeTeamPage() {
    const container = document.getElementById('tab-team');
    if (container) container.classList.add('hidden');
    const matchesTab = document.getElementById('tab-matches');
    if (matchesTab) matchesTab.classList.remove('hidden');
}
