
(function() {
  const box = document.createElement('div');
  box.id = 'fz-live-box';
  box.innerHTML = '<div class="fz-live-head">🔴 LIVE</div><div id="fz-live-list"><div class="fz-live-empty">Нет активных матчей</div></div>';
  document.body.appendChild(box);

  function render(matches) {
    const list = document.getElementById('fz-live-list');
    if (!matches || !matches.length) {
      list.innerHTML = '<div class="fz-live-empty">Нет активных матчей</div>';
      return;
    }
    list.innerHTML = matches.map(m => {
      const hs = m.home_score == null ? 0 : m.home_score;
      const as = m.away_score == null ? 0 : m.away_score;
      const min = m.minute ? m.minute + "'" : '';
      return `<div class="fz-live-item">
        <span class="fz-live-score">${m.home} <b>${hs}:${as}</b> ${m.away}</span>
        <span class="fz-live-min">${min}</span>
      </div>`;
    }).join('');
  }

  async function load() {
    try {
      const r = await fetch('/api/matches/live');
      render(await r.json());
    } catch (e) {}
  }

  let ws;
  function connect() {
    const proto = location.protocol === 'https:' ? 'wss' : 'ws';
    ws = new WebSocket(`${proto}://${location.host}/ws/live`);
    ws.onmessage = (e) => {
      try {
        const msg = JSON.parse(e.data);
        if (msg.type === 'live_update') render(msg.matches);
      } catch (_) {}
    };
    ws.onclose = () => setTimeout(connect, 3000);
  }

  load();
  connect();
  setInterval(load, 60000);
})();
