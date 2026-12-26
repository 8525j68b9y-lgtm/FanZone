
(function() {
  const btn = document.createElement('button');
  btn.id = 'fz-lb-btn';
  btn.textContent = '🏆 Лидеры';
  document.body.appendChild(btn);

  const modal = document.createElement('div');
  modal.id = 'fz-lb-modal';
  modal.innerHTML = `
    <div class="fz-lb-box">
      <div class="fz-lb-head">
        <h3>🏆 Таблица лидеров прогнозов</h3>
        <button class="fz-lb-close" id="fz-lb-close">×</button>
      </div>
      <div id="fz-lb-list" class="fz-lb-sub">Загрузка...</div>
    </div>
  `;
  document.body.appendChild(modal);

  btn.onclick = async () => {
    modal.classList.add('open');
    const list = document.getElementById('fz-lb-list');
    list.textContent = 'Загрузка...';
    try {
      const res = await fetch('/api/leaderboard');
      const data = await res.json();
      if (!data.length) {
        list.innerHTML = '<div style="padding:16px 0">Пока нет прогнозов. Сделай первый!</div>';
        return;
      }
      list.innerHTML = data.map((u, i) => `
        <div class="fz-lb-row">
          <strong>#${i + 1}</strong>
          <div>
            <div>${u.username}</div>
            <div class="fz-lb-sub">прогнозов: ${u.predictions}</div>
          </div>
          <div class="fz-lb-sub">точных: ${u.exact_hits}</div>
          <div class="fz-lb-pts">${u.points} очк.</div>
        </div>
      `).join('');
    } catch (e) {
      list.textContent = 'Ошибка загрузки таблицы';
    }
  };

  document.getElementById('fz-lb-close').onclick = () => modal.classList.remove('open');
  modal.onclick = (e) => { if (e.target === modal) modal.classList.remove('open'); };
})();
