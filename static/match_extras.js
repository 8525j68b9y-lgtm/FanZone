(function () {
  if (window.__matchExtrasLoaded) return;
  window.__matchExtrasLoaded = true;

  function esc(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  }

  function statRow(label, h, a, suffix) {
    const hv = h == null ? 0 : h, av = a == null ? 0 : a;
    const total = hv + av;
    const hp = total > 0 ? Math.round(100 * hv / total) : 50;
    return `
      <div class="stat-row">
        <div class="stat-num">${hv}${suffix || ""}</div>
        <div class="stat-bar-wrap">
          <div class="stat-label">${esc(label)}</div>
          <div class="stat-bar">
            <div class="stat-bar-home" style="width:${hp}%"></div>
            <div class="stat-bar-away" style="width:${100 - hp}%"></div>
          </div>
        </div>
        <div class="stat-num">${av}${suffix || ""}</div>
      </div>`;
  }

  function renderStats(stats, match) {
    if (!stats) return "";
    if (stats.available === false) {
      return `<div class="match-extra-card">
        <h3>📊 Расширенная статистика</h3>
        <div class="empty-state">Статистика этого матча пока не заполнена.</div>
      </div>`;
    }
    const s = stats;
    const isPerc = (h, a) => {
      const total = (h || 0) + (a || 0);
      return total > 0 ? Math.round(100 * (h || 0) / total) : 50;
    };
    const possH = s.possession_home || 0, possA = s.possession_away || 0;
    const possTotal = possH + possA || 100;
    const possPctH = Math.round(100 * possH / possTotal);
    return `<div class="match-extra-card">
      <h3>📊 Расширенная статистика</h3>
      ${statRow("Удары", s.shots_home, s.shots_away)}
      ${statRow("Удары в створ", s.shots_on_target_home, s.shots_on_target_away)}
      <div class="stat-row">
        <div class="stat-num">${possH}%</div>
        <div class="stat-bar-wrap">
          <div class="stat-label">Владение</div>
          <div class="stat-bar">
            <div class="stat-bar-home" style="width:${possPctH}%"></div>
            <div class="stat-bar-away" style="width:${100 - possPctH}%"></div>
          </div>
        </div>
        <div class="stat-num">${possA}%</div>
      </div>
      ${statRow("Угловые", s.corners_home, s.corners_away)}
      ${statRow("🟨 Жёлтые", s.yellow_home, s.yellow_away)}
      ${statRow("🟥 Красные", s.red_home, s.red_away)}
    </div>`;
  }

  function eventIcon(type) {
    if (type === "goal") return "⚽";
    if (type === "yellow") return "🟨";
    if (type === "red") return "🟥";
    if (type === "sub") return "🔄";
    if (type === "injury") return "🚑";
    return "📌";
  }

  function renderEvents(events, match) {
    const list = Array.isArray(events) ? events : [];
    if (!list.length) {
      return `<div class="match-extra-card">
        <h3>⏱️ События матча</h3>
        <div class="empty-state">Событий пока нет.</div>
      </div>`;
    }
    const items = list.map(e => {
      const team = e.team === "home" ? (match && match.home_team) || "Хозяева"
                  : e.team === "away" ? (match && match.away_team) || "Гости"
                  : "";
      return `<div class="event-row event-${esc(e.type)}">
        <div class="event-minute">${e.minute}'</div>
        <div class="event-icon">${eventIcon(e.type)}</div>
        <div class="event-body">
          <div class="event-player">${esc(e.player || "")}</div>
          ${team ? `<div class="event-team">${esc(team)}</div>` : ""}
          ${e.detail ? `<div class="event-detail">${esc(e.detail)}</div>` : ""}
        </div>
      </div>`;
    }).join("");
    return `<div class="match-extra-card">
      <h3>⏱️ События матча</h3>
      <div class="events-timeline">${items}</div>
    </div>`;
  }

  // Перехватываем loadStats — после оригинального рендера добавляем свои блоки
  const origLoadStats = window.loadStats;
  if (typeof origLoadStats === "function" && !origLoadStats.__wrapped) {
    window.loadStats = async function (matchId) {
      await origLoadStats.apply(this, arguments);
      const box = document.querySelector("#stats-box");
      if (!box) return;
      try {
        const [statsData, eventsData] = await Promise.all([
          window.api ? window.api(`/api/matches/${matchId}/stats`) : Promise.resolve(null),
          window.api ? window.api(`/api/matches/${matchId}/events`).catch(() => []) : Promise.resolve([])
        ]);
        const match = (window.state && window.state.currentMatchData) || {};
        const statsHtml = statsData ? renderStats(statsData.stats, match) : "";
        const eventsHtml = renderEvents(eventsData, match);
        box.insertAdjacentHTML("beforeend", statsHtml + eventsHtml);
      } catch (e) {
        console.error("[match_extras] error:", e);
      }
    };
    window.loadStats.__wrapped = true;
  }
})();
