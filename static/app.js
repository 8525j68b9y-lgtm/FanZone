
function getTeamAvatar(teamName, logoUrl) {
    const initials = teamName ? teamName.substring(0, 2).toUpperCase() : '??';
    return `<div class="teamAvatar" style="background: linear-gradient(135deg, #333, #555);">
        <img src="${logoUrl || ''}" onerror="this.style.display='none'; this.parentElement.innerText='${initials}'" alt="${teamName}">
    </div>`;
}

const state = {
    token: localStorage.getItem("fz_token") || null,
    user: null,
    currentMatch: null,
    currentMatchData: null,
    ws: null,
    currentCommunity: null,
    currentLeague: null,
    filter: localStorage.getItem("fz_filter") || "top",
    viewProfileId: null,
    teams: null,
};

const $ = (s) => document.querySelector(s);

const ROLE_LABEL = {
    admin: "👑 Админ",
    trusted: "⭐ Доверенный",
    active: "Активный",
    newbie: "Новичок",
};

const api = async (path, opts = {}) => {
    const headers = { "Content-Type": "application/json", ...(opts.headers || {}) };
    if (state.token) headers.Authorization = "Bearer " + state.token;
    const res = await fetch(path, { ...opts, headers });
    const text = await res.text();
    let data;
    try { data = JSON.parse(text); } catch { data = text; }
    if (!res.ok) throw new Error(data.detail || data || "Ошибка");
    return data;
};

function escapeHtml(s) {
    return String(s).replace(/[&<>"']/g, c => (
        { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]
    ));
}

function showNewAchievements(list) {
    if (!list || !list.length) return;
    const names = list.map(a => `${a.icon} «${a.name}»`).join(", ");
    setTimeout(() => alert("Новое достижение: " + names), 100);
}

function teamAvatar(name, logoUrl) {
    const initials = (String(name || "?").trim().split(/\s+/)
        .map(w => w[0] || "").join("").slice(0, 2) || "?").toUpperCase();
    const validLogo = logoUrl && /^https?:\/\//i.test(logoUrl);
    if (validLogo) {
        return `<span class="team-logo-wrap"><img class="team-logo" src="${escapeHtml(logoUrl)}" alt="" onerror="this.style.display='none';if(this.nextElementSibling)this.nextElementSibling.style.display='inline'"><span class="team-initials">${escapeHtml(initials)}</span></span>`;
    }
    return `<span class="team-logo-wrap"><span class="team-initials" style="display:inline">${escapeHtml(initials)}</span></span>`;
}

function formatKickoff(iso) {
    if (!iso) return "";
    try {
        const d = new Date(iso);
        const now = new Date();
        const hh = String(d.getHours()).padStart(2, "0");
        const mm = String(d.getMinutes()).padStart(2, "0");
        if (d.toDateString() === now.toDateString()) return `сегодня ${hh}:${mm}`;
        const tomorrow = new Date(now); tomorrow.setDate(tomorrow.getDate() + 1);
        if (d.toDateString() === tomorrow.toDateString()) return `завтра ${hh}:${mm}`;
        const dd = String(d.getDate()).padStart(2, "0");
        const mo = String(d.getMonth() + 1).padStart(2, "0");
        return `${dd}.${mo} ${hh}:${mm}`;
    } catch { return ""; }
}

const TOP_KEYWORDS = [
    "premier league", "la liga", "serie a", "bundesliga", "ligue 1",
    "champions league", "europa league", "conference league",
    "fa cup", "copa del rey", "coppa italia", "dfb-pokal", "coupe de france",
    "english premier", "championship", "euro 20",
    "апл", "рпл", "ла лига", "серия а", "бундеслига", "лига 1",
    "лига чемпионов", "лига европы", "премьер-лига", "премьер лига",
];

function isTopLeague(league) {
    const low = String(league || "").toLowerCase();
    return TOP_KEYWORDS.some(k => low.includes(k));
}

function setFilter(mode) {
    state.filter = mode;
    localStorage.setItem("fz_filter", mode);
    ["top","all","club","live","scheduled","finished"].forEach(id => {
        const el = $("#filter-" + id);
        if (el) el.classList.toggle("active", mode === id);
    });
    loadMatches();
}

function updateClubFilterButton() {
    const btn = $("#filter-club");
    if (!btn) return;
    const club = state.user && state.user.favorite_club;
    btn.classList.toggle("hidden", !club);
    if (club) {
        btn.textContent = `⭐ ${club}`;
    }
    if (!club && state.filter === "club") {
        setFilter("top");
    }
}

$("#filter-top").onclick = () => setFilter("top");
$("#filter-all").onclick = () => setFilter("all");
$("#filter-live").onclick = () => setFilter("live");
$("#filter-scheduled").onclick = () => setFilter("scheduled");
$("#filter-finished").onclick = () => setFilter("finished");
const clubBtnInit = $("#filter-club");
if (clubBtnInit) clubBtnInit.onclick = () => setFilter("club");

function setAuth(token, user) {
    state.token = token;
    state.user = user;
    if (token) localStorage.setItem("fz_token", token);
    else localStorage.removeItem("fz_token");
    renderAuth();
    updateNotifBadge();
}

function renderAuth() {
    const box = $("#auth-box");
    const adminBtn = document.getElementById("admin-tab-btn");
    const isAdmin = state.user && state.user.role === "admin";
    if (adminBtn) adminBtn.classList.toggle("hidden", !isAdmin);

    if (state.user) {
        const av = state.user.avatar_url
            ? `<img class="auth-avatar" src="${escapeHtml(state.user.avatar_url)}">`
            : "";
        const badge = state.user.is_verified ? "" : " ⚠️";
        const roleBadge = state.user.role === "admin" ? " 👑" : (state.user.role === "trusted" ? " ⭐" : "");
        box.innerHTML = `${av}<span>${escapeHtml(state.user.username)}${roleBadge}${badge} · ⭐ ${state.user.reputation}</span>
      <button id="logout-btn">Выйти</button>`;
        $("#logout-btn").onclick = () => setAuth(null, null);
    } else {
        box.innerHTML = `<button id="login-btn">Войти</button>
      <button id="register-btn">Регистрация</button>`;
        $("#login-btn").onclick = () => showAuthForm("login");
        $("#register-btn").onclick = () => showAuthForm("register");
    }

    updateClubFilterButton();

    const currentTab = document.querySelector("nav button.active");
    if (currentTab && currentTab.dataset.tab === "admin" && !isAdmin) {
        const matchesBtn = document.querySelector('nav button[data-tab="matches"]');
        if (matchesBtn) matchesBtn.click();
    }
}

function showAuthForm(mode) {
    const isReg = mode === "register";
    const box = $("#auth-box");
    box.innerHTML = `
    <input id="f-user" placeholder="Имя">
    ${isReg ? '<input id="f-email" placeholder="Email" type="email">' : ''}
    <input id="f-pass" type="password" placeholder="Пароль">
    ${isReg ? '<input id="f-pass2" type="password" placeholder="Пароль ещё раз">' : ''}
    ${isReg ? '<input id="f-club" placeholder="Любимый клуб" list="team-suggestions">' : ''}
    <button id="f-submit">${isReg ? "Создать" : "Войти"}</button>
    <button id="f-cancel">Отмена</button>
  `;
    $("#f-cancel").onclick = renderAuth;
    $("#f-submit").onclick = async () => {
        try {
            if (isReg) {
                const p1 = $("#f-pass").value, p2 = $("#f-pass2").value;
                if (p1 !== p2) return alert("Пароли не совпадают");
                if (p1.length < 6) return alert("Пароль минимум 6 символов");
            }
            const body = { username: $("#f-user").value, password: $("#f-pass").value };
            if (isReg) {
                body.email = $("#f-email").value;
                body.favorite_club = $("#f-club").value;
            }
            const data = await api(isReg ? "/api/register" : "/api/login",
                { method: "POST", body: JSON.stringify(body) });
            setAuth(data.token, data.user);
            loadMatches();
            if (isReg && !data.user.is_verified) showVerifyForm(true);
        } catch (e) { alert(e.message); }
    };
}

function showVerifyForm(afterRegister) {
    const box = $("#auth-box");
    box.innerHTML = `
    <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
      <span>Код из письма:</span>
      <input id="v-code" placeholder="6 цифр" maxlength="6" style="width:80px">
      <button id="v-submit">Подтвердить</button>
      <button id="v-resend">Отправить ещё</button>
      ${afterRegister ? '<button id="v-skip">Позже</button>' : ''}
    </div>
  `;
    $("#v-submit").onclick = async () => {
        try {
            const res = await api("/api/verify-email", {
                method: "POST",
                body: JSON.stringify({ code: $("#v-code").value }),
            });
            state.user = await api("/api/me");
            renderAuth();
            alert("Email подтверждён!");
            showNewAchievements(res.new_achievements);
        } catch (e) { alert(e.message); }
    };
    $("#v-resend").onclick = async () => {
        try {
            await api("/api/me/resend-code", { method: "POST" });
            alert("Код отправлен повторно (смотрите терминал сервера)");
        } catch (e) { alert(e.message); }
    };
    const skip = $("#v-skip");
    if (skip) skip.onclick = renderAuth;
}

document.querySelectorAll("nav button").forEach(btn => {
    btn.onclick = () => {
        document.querySelectorAll("nav button").forEach(b => b.classList.remove("active"));
        btn.classList.add("active");
        document.querySelectorAll("main > section").forEach(s => s.classList.add("hidden"));
        $("#tab-" + btn.dataset.tab).classList.remove("hidden");
        if (btn.dataset.tab === "feed") loadFeed();
        if (btn.dataset.tab === "notifications") loadNotifications();
        if (btn.dataset.tab === "communities") loadCommunities();
        if (btn.dataset.tab === "leaderboard") loadLeaderboardTab();
        if (btn.dataset.tab === "profile") { state.viewProfileId = null; loadProfile(null); }
        if (btn.dataset.tab === "admin") loadAdmin();
        if (btn.dataset.tab === "matches") loadMatches();
    };
});

document.querySelectorAll("#sub-tabs button").forEach(b => {
    b.onclick = () => setSubTab(b.dataset.sub);
});

function setSubTab(name) {
    document.querySelectorAll("#sub-tabs button").forEach(b => {
        b.classList.toggle("active", b.dataset.sub === name);
    });
    ["chat", "predict", "vote", "stats"].forEach(s => {
        $("#sub-" + s).classList.toggle("hidden", s !== name);
    });
    if (name === "stats" && state.currentMatch) {
        loadStats(state.currentMatch);
    }
}

async function loadTeams(force) {
    if (state.teams && force !== true) return state.teams;
    let teams = [];
    try { teams = await api("/api/teams"); } catch { }
    state.teams = teams;
    let dl = document.getElementById("team-suggestions");
    if (!dl) {
        dl = document.createElement("datalist");
        dl.id = "team-suggestions";
        document.body.appendChild(dl);
    }
    dl.innerHTML = teams.map(t => `<option value="${escapeHtml(t)}"></option>`).join("");
    return teams;
}

function getLeagueFlag(league) {
    let low = String(league || "").toLowerCase();
    try { low = low.normalize("NFD").replace(/[\u0300-\u036f]/g, ""); } catch(e) {}
    const map = window.LEAGUE_FLAGS_MAP || {};
    const keys = Object.keys(map).sort((a, b) => b.length - a.length);
    for (const key of keys) {
        if (low.includes(key)) return map[key];
    }
    return "⚽";
}

function addLeagueFlags() {
    // Добавляем флаги к заголовкам групп лиг (жёлтые надписи)
    document.querySelectorAll('.league-group-title, .match-league-header').forEach(el => {
        if (el.dataset.flagged) return;
        el.dataset.flagged = '1';
        const leagueName = el.textContent.trim();
        const flag = getLeagueFlag(leagueName);
        const flagSpan = document.createElement('span');
        flagSpan.style.cssText = 'margin-right:6px;';
        flagSpan.textContent = flag;
        el.insertBefore(flagSpan, el.firstChild);
    });
    
    // Добавляем флаги к названиям лиг внутри карточек матчей
    document.querySelectorAll('.match-league').forEach(el => {
        if (el.dataset.flagged) return;
        el.dataset.flagged = '1';
        const leagueName = el.textContent.trim();
        const flag = getLeagueFlag(leagueName);
        const flagSpan = document.createElement('span');
        flagSpan.style.cssText = 'margin-right:6px;';
        flagSpan.textContent = flag;
        el.insertBefore(flagSpan, el.firstChild);
    });
}

async function loadMatches() {
    let filterPanel = document.getElementById('fz-filter-panel');
    if (filterPanel === null) {
        const anchor = document.getElementById('match-list');
        filterPanel = document.createElement('div');
        filterPanel.id = 'fz-filter-panel';
        filterPanel.style.cssText = 'display:flex; gap:10px; padding:10px; background:#2a2a2a; border-radius:8px; margin-bottom:15px; flex-wrap:wrap;';
        filterPanel.innerHTML = `
            <div style="flex:1; min-width:150px; position:relative;">
            <input type="text" id="fz-search" placeholder="Поиск команды..." list="team-suggestions" style="width:100%; padding:6px 28px 6px 6px; border-radius:4px; border:1px solid #444; background:#333; color:#fff; box-sizing:border-box;">
            <button id="fz-search-clear" style="position:absolute; right:6px; top:50%; transform:translateY(-50%); background:none; border:none; color:#888; font-size:18px; cursor:pointer; display:none; padding:0 4px; line-height:1;">&times;</button>
        </div>
            <input type="date" id="fz-date" style="padding:6px; border-radius:4px; border:1px solid #444; background:#333; color:#fff;">
        `;
        if (anchor) { anchor.parentNode.insertBefore(filterPanel, anchor); } else { document.body.prepend(filterPanel); }
        
        document.getElementById('fz-search').addEventListener('input', loadMatches);
        document.getElementById('fz-date').addEventListener('change', loadMatches);
        const clearBtn = document.getElementById('fz-search-clear');
        const searchInput = document.getElementById('fz-search');
        clearBtn.onclick = () => {
            searchInput.value = '';
            clearBtn.style.display = 'none';
            loadMatches();
        };
        searchInput.addEventListener('input', () => {
            clearBtn.style.display = searchInput.value ? 'block' : 'none';
        });
        loadTeams();
    }

    const searchVal = document.getElementById('fz-search')?.value || '';
    const dateVal = document.getElementById('fz-date')?.value || '';
    let url = '/api/matches?limit=800';
    if (searchVal) url += '&search=' + encodeURIComponent(searchVal);
    if (dateVal) url += '&date=' + dateVal;

    const list = await api(url);
    const box = $("#match-list");
    const hide = state.user && state.user.spoiler_free;

    let filtered;
    if (state.filter === "top") {
        filtered = list.filter(m => m.is_top);
    } else if (state.filter === "club") {
        const club = (state.user && state.user.favorite_club || "").toLowerCase().trim();
        if (!club) {
            filtered = [];
        } else {
            filtered = list.filter(m =>
                (m.home_team || "").toLowerCase().includes(club) ||
                (m.away_team || "").toLowerCase().includes(club)
            );
        }
    } else if (state.filter === "live") {
        filtered = list.filter(m => m.status === "live");
    } else if (state.filter === "finished") {
        filtered = list.filter(m => m.status === "finished");
    } else if (state.filter === "scheduled") {
        filtered = list.filter(m => m.status === "scheduled");
    } else {
        filtered = list;
    }

    const __ord = { live: 0, scheduled: 1, finished: 2 };
    filtered.sort((a, b) => {
        const ta = a.tier ?? 99, tb = b.tier ?? 99;
        if (ta !== tb) return ta - tb;
        const oa = __ord[a.status] ?? 3, ob = __ord[b.status] ?? 3;
        if (oa !== ob) return oa - ob;
        if (a.status === "scheduled") return new Date(a.kickoff) - new Date(b.kickoff);
        if (a.status === "finished") return new Date(b.kickoff) - new Date(a.kickoff);
        return 0;
    });

    if (!filtered.length) {
        let msg;
        if (state.filter === "top") {
            msg = `Топ-матчей сейчас нет. <button id="show-all-btn" class="btn-secondary">Показать все матчи</button>`;
        } else if (state.filter === "club") {
            msg = `Нет матчей с участием «${escapeHtml(state.user?.favorite_club || "")}». <button id="show-all-btn" class="btn-secondary">Показать все матчи</button>`;
        } else if (state.filter === "live") {
            msg = `Сейчас нет матчей в прямом эфире. <button id="show-all-btn" class="btn-secondary">Показать все матчи</button>`;
        } else if (state.filter === "scheduled") {
            msg = `Предстоящих матчей пока нет. <button id="show-all-btn" class="btn-secondary">Показать все матчи</button>`;
        } else if (state.filter === "finished") {
            msg = `Завершённых матчей пока нет. <button id="show-all-btn" class="btn-secondary">Показать все матчи</button>`;
        } else {
            msg = `Матчей пока нет. Подождите пару минут — SportScore обновляет данные.`;
        }
        box.innerHTML = `<div class="empty-state">${msg}</div>`;
        const showAll = $("#show-all-btn");
        if (showAll) showAll.onclick = () => setFilter("all");
        return list;
    }

    box.innerHTML = filtered.map(m => {
        let scoreHtml, statusHtml;
        if (m.status === "scheduled") {
            scoreHtml = `<span class="score-vs">vs</span>`;
            statusHtml = `<span class="match-status status-scheduled">${formatKickoff(m.kickoff) || "Скоро"}</span>`;
        } else {
            scoreHtml = hide
                ? `<span class="score-val">? : ?</span>`
                : `<span class="score-val">${m.home_score} : ${m.away_score}</span>`;
            statusHtml = m.status === "live"
                ? `<span class="match-status status-live">${m.minute > 0 ? "● LIVE " + m.minute + "'" : "● LIVE"}</span>`
                : `<span class="match-status status-finished">Завершён</span>`;
        }
        const isSelected = state.currentMatch === m.id;

        return `
      <div class="match-card ${m.status === "live" ? "live" : ""} ${isSelected ? "selected" : ""}" data-id="${m.id}">
        <div class="match-league">${escapeHtml(m.league || "—")}</div>
        <div class="match-row">
          <div class="match-side match-home">
            ${teamAvatar(m.home_team, m.home_logo)}
            <span class="team-name">${escapeHtml(m.home_team)}</span>
          </div>
          <div class="match-score">
            ${scoreHtml}
            ${statusHtml}
          </div>
          <div class="match-side match-away">
            <span class="team-name">${escapeHtml(m.away_team)}</span>
            ${teamAvatar(m.away_team, m.away_logo)}
          </div>
        </div>
      </div>
    `;
    }).join("");

    box.querySelectorAll(".match-card").forEach(card => {
        card.onclick = () => {
            const id = Number(card.dataset.id);
            const match = list.find(x => x.id === id);
            if (match) openMatch(id, match);
        };
    });

    addLeagueFlags();

    return list;
}

function renderMatchHeader(match) {
    const hide = state.user && state.user.spoiler_free;
    const header = $("#detail-header");

    let scoreHtml, statusHtml;
    if (match.status === "scheduled") {
        scoreHtml = `<span class="detail-vs">vs</span>`;
        statusHtml = `<div class="detail-status status-scheduled">${formatKickoff(match.kickoff) || "Скоро"}</div>`;
    } else {
        scoreHtml = hide
            ? `<span class="detail-score-val">? : ?</span>`
            : `<span class="detail-score-val">${match.home_score} : ${match.away_score}</span>`;
        statusHtml = match.status === "live"
            ? `<div class="detail-status status-live">${match.minute > 0 ? "● LIVE " + match.minute + "'" : "● LIVE"}</div>`
            : `<div class="detail-status status-finished">Завершён</div>`;
    }

    header.innerHTML = `
    <div class="detail-league-row">
      ${match.league ? `<div class="detail-league">${escapeHtml(match.league)}</div>` : "<div></div>"}
      <button class="share-btn" id="share-match-btn" title="Скопировать ссылку на матч">🔗</button>
    </div>
    <div class="detail-score-row">
      <div class="detail-team detail-team-home">
        ${teamAvatar(match.home_team, match.home_logo)}
        <span class="detail-team-name">${escapeHtml(match.home_team)}</span>
      </div>
      <div class="detail-score">
        ${scoreHtml}
        ${statusHtml}
      </div>
      <div class="detail-team detail-team-away">
        <span class="detail-team-name">${escapeHtml(match.away_team)}</span>
        ${teamAvatar(match.away_team, match.away_logo)}
      </div>
    </div>
    ${match.story && !hide ? `<div class="match-story">📖 ${escapeHtml(match.story)}</div>` : ""}
  `;

    const shareBtn = $("#share-match-btn");
    if (shareBtn) {
        shareBtn.onclick = async () => {
            const url = `${location.origin}${location.pathname}#match-${match.id}`;
            try {
                await navigator.clipboard.writeText(url);
                shareBtn.textContent = "✅";
                setTimeout(() => { shareBtn.textContent = "🔗"; }, 1500);
            } catch {
                prompt("Скопируйте ссылку:", url);
            }
        };
    }
}

async function openMatch(id, match) {
    state.currentMatch = id;
    state.currentMatchData = match;
    renderMatchHeader(match);
    try { history.replaceState(null, "", `#match-${id}`); } catch { }

    document.querySelectorAll(".match-card").forEach(c => {
        c.classList.toggle("selected", Number(c.dataset.id) === id);
    });

    $("#sub-tabs").classList.remove("hidden");
    setSubTab("chat");
    $("#sub-chat").classList.remove("hidden");

    const msgs = await api(`/api/matches/${id}/messages`);
    const box = $("#chat-messages");
    box.innerHTML = "";
    if (msgs.length === 0) {
        box.innerHTML = `<div class="empty-state">Пока никто не пишет. Будьте первым!</div>`;
    } else {
        msgs.forEach(renderMessage);
    }
    box.scrollTop = box.scrollHeight;

    connectWS(id);
    loadPrediction(id);
    loadVotes(id);
}

function renderMessage(m) {
    const box = $("#chat-messages");
    const el = document.createElement("div");
    el.className = "msg";
    const av = m.avatar_url
        ? `<img class="msg-avatar user-link" data-user-id="${m.user_id}" src="${escapeHtml(m.avatar_url)}" alt="">`
        : `<span class="msg-avatar msg-avatar-initials user-link" data-user-id="${m.user_id}">${escapeHtml((m.username || "?")[0].toUpperCase())}</span>`;
    const isOwn = state.user && state.user.id === m.user_id;
    const roleBadge = m.role === "admin" ? " 👑" : (m.role === "trusted" ? " ⭐" : "");
    const likesCount = m.likes_count || 0;
    const likedClass = m.liked_by_me ? "liked" : "";
    const likeBtn = `<button class="msg-like ${likedClass}" data-msg-id="${m.id}" title="Нравится">👍 <span class="like-count">${likesCount}</span></button>`;
    const reportBtn = isOwn ? "" : `<button class="msg-report" data-msg-id="${m.id}" title="Пожаловаться">⚠</button>`;
    const username = `<b class="user-link" data-user-id="${m.user_id}">${escapeHtml(m.username)}${roleBadge}</b>`;

    el.innerHTML = `${av}<div class="msg-body">${username}: ${escapeHtml(m.text)}</div><div class="msg-actions">${likeBtn}${reportBtn}</div>`;
    box.appendChild(el);
    box.scrollTop = box.scrollHeight;
}

$("#chat-messages").addEventListener("click", async (e) => {
    if (e.target.closest(".user-link")) return;
    const likeBtn = e.target.closest(".msg-like");
    if (likeBtn) {
        if (!state.user) return alert("Нужно войти");
        if (!state.user.is_verified) return alert("Подтвердите email");
        const id = likeBtn.dataset.msgId;
        try {
            const res = await api(`/api/messages/${id}/like`, { method: "POST" });
            const countEl = likeBtn.querySelector(".like-count");
            const cur = Number(countEl.textContent || 0);
            countEl.textContent = res.liked ? cur + 1 : Math.max(0, cur - 1);
            likeBtn.classList.toggle("liked", res.liked);
        } catch (e) { alert(e.message); }
        return;
    }
    const reportBtn = e.target.closest(".msg-report");
    if (reportBtn) {
        if (!state.user) return alert("Нужно войти");
        if (!state.user.is_verified) return alert("Подтвердите email в профиле");
        const id = reportBtn.dataset.msgId;
        if (!confirm("Пожаловаться на это сообщение?")) return;
        try {
            await api(`/api/messages/${id}/report`, {
                method: "POST",
                body: JSON.stringify({ reason: "Нарушение правил" }),
            });
            reportBtn.disabled = true;
            reportBtn.textContent = "✓";
            alert("Жалоба отправлена. После 3 жалоб сообщение будет скрыто.");
        } catch (err) { alert(err.message); }
        return;
    }
});

function connectWS(matchId) {
    if (state.ws) { try { state.ws.close(); } catch { } }
    if (!state.token) return;
    const proto = location.protocol === "https:" ? "wss:" : "ws:";
    const ws = new WebSocket(`${proto}//${location.host}/ws/chat/${matchId}?token=${state.token}`);
    state.ws = ws;
    ws.onmessage = (e) => {
        const data = JSON.parse(e.data);
        if (data.error) { alert("Модерация: " + data.error); return; }
        if (data.type === "achievement") {
            const a = data.achievement;
            alert(`Новое достижение: ${a.icon} «${a.name}»\n${a.description}`);
            return;
        }
        renderMessage(data);
    };
    ws.onclose = () => {
        if (state.currentMatch === matchId) setTimeout(() => connectWS(matchId), 2000);
    };
}

$("#msg-send").onclick = () => {
    const input = $("#msg-input");
    const text = input.value.trim();
    if (!text || !state.ws || state.ws.readyState !== 1) return;
    state.ws.send(JSON.stringify({ text }));
    input.value = "";
};
$("#msg-input").addEventListener("keydown", e => {
    if (e.key === "Enter") $("#msg-send").click();
});

async function loadPrediction(matchId) {
    const box = $("#predict-box");
    if (!state.user) {
        box.innerHTML = "<p>Войдите, чтобы делать прогнозы.</p>";
        return;
    }
    if (!state.user.is_verified) {
        box.innerHTML = "<p>Подтвердите email в профиле, чтобы делать прогнозы.</p>";
        return;
    }
    const match = await api(`/api/matches/${matchId}`);
    const mine = await api(`/api/matches/${matchId}/prediction/me`);
    const all = await api(`/api/matches/${matchId}/predictions`);
    const pstats = await api(`/api/matches/${matchId}/prediction-stats`);
    const hide = state.user && state.user.spoiler_free;

    const editable = match.status !== "finished";
    let form = "";
    if (editable) {
        form = `
      <div class="predict-form">
        <label>Ваш прогноз счёта (${escapeHtml(match.home_team)} — ${escapeHtml(match.away_team)}):</label>
        <div class="predict-row">
          <input id="pred-home" type="number" min="0" max="99" value="${mine ? mine.home_score : 0}">
          <span>:</span>
          <input id="pred-away" type="number" min="0" max="99" value="${mine ? mine.away_score : 0}">
          <button id="pred-save">${mine ? "Изменить прогноз" : "Сохранить прогноз"}</button>
        </div>
        <small>Точный счёт = +3 к репутации, верный исход = +1</small>
      </div>
    `;
    } else {
        form = `<p>Матч завершён. Прогнозы зафиксированы.</p>`;
    }

    let percentBar = "";
    if (pstats.total > 0) {
        percentBar = `
      <div class="pred-percent-bar">
        <div class="pred-percent-label">Вера болельщиков (${pstats.total} прогнозов):</div>
        <div class="pred-percent-track">
          <span class="pred-percent-home" style="width:${Math.max(pstats.home_win, 0)}%">🏠 ${pstats.home_win}%</span>
          <span class="pred-percent-draw" style="width:${Math.max(pstats.draw, 0)}%">🤝 ${pstats.draw}%</span>
          <span class="pred-percent-away" style="width:${Math.max(pstats.away_win, 0)}%">✈️ ${pstats.away_win}%</span>
        </div>
        ${pstats.popular_scores.length ? `
          <div class="pred-popular">
            <b>Популярные счета:</b>
            ${pstats.popular_scores.map(s => `<span class="pred-popular-item">${s.home_score}:${s.away_score} <small>×${s.count}</small></span>`).join("")}
          </div>
        ` : ""}
      </div>
    `;
    }

    const hideOthers = hide && match.status !== "finished";
    let allHtml;
    if (hideOthers) {
        allHtml = `<div class="empty-state" style="padding:8px">Прогнозы других скрыты в режиме «без спойлеров» до завершения матча.</div>`;
    } else {
        allHtml = all.length ? all.map(p => `
      <div class="pred-item">
        <span>
          ${p.avatar_url ? `<img class="msg-avatar user-link" data-user-id="${p.user_id}" src="${escapeHtml(p.avatar_url)}">` : ""}
          <b class="user-link" data-user-id="${p.user_id}">${escapeHtml(p.username)}</b> — ${p.home_score}:${p.away_score}
        </span>
        ${p.points > 0 ? `<span class="pred-points">+${p.points}</span>` : ""}
      </div>
    `).join("") : "<i>Пока никто не прогнозировал</i>";
    }

    box.innerHTML = `
    ${form}
    ${percentBar}
    <h4 style="margin:16px 0 8px">Прогнозы болельщиков</h4>
    <div class="predict-list">${allHtml}</div>
  `;

    if (editable) {
        $("#pred-save").onclick = async () => {
            try {
                const res = await api(`/api/matches/${matchId}/prediction`, {
                    method: "POST",
                    body: JSON.stringify({
                        home_score: Number($("#pred-home").value),
                        away_score: Number($("#pred-away").value),
                    }),
                });
                showNewAchievements(res.new_achievements);
                loadPrediction(matchId);
            } catch (e) { alert(e.message); }
        };
    }
}

async function loadVotes(matchId) {
    const box = $("#vote-box");
    if (!state.user) {
        box.innerHTML = "<p>Войдите, чтобы голосовать.</p>";
        return;
    }
    if (!state.user.is_verified) {
        box.innerHTML = "<p>Подтвердите email в профиле, чтобы голосовать.</p>";
        return;
    }
    const votes = await api(`/api/matches/${matchId}/votes`);
    const mine = await api(`/api/matches/${matchId}/vote/me`);
    const match = state.currentMatchData;

    const list = votes.length ? votes.map(v => `
    <div class="vote-item">
      <b>${escapeHtml(v.player_name)}</b>
      <span>${v.count} голос${v.count === 1 ? "" : (v.count >= 2 && v.count <= 4) ? "а" : "ов"}</span>
    </div>
  `).join("") : "<i>Пока никто не голосовал</i>";

    box.innerHTML = `
    <div class="vote-form">
      <label>Ваш лучший игрок матча ${escapeHtml(match.home_team)} — ${escapeHtml(match.away_team)}:</label>
      <div class="vote-row">
        <input id="vote-name" placeholder='Например: "Соболев" или "№10 Зенит"' value="${mine ? escapeHtml(mine.player_name) : ""}">
        <button id="vote-save">${mine ? "Изменить голос" : "Голосовать"}</button>
      </div>
    </div>
    <h4 style="margin:16px 0 8px">Голоса болельщиков</h4>
    <div class="vote-list">${list}</div>
  `;

    $("#vote-save").onclick = async () => {
        try {
            const name = $("#vote-name").value.trim();
            if (!name) return alert("Введите имя игрока");
            const res = await api(`/api/matches/${matchId}/vote`, {
                method: "POST",
                body: JSON.stringify({ player_name: name }),
            });
            showNewAchievements(res.new_achievements);
            loadVotes(matchId);
        } catch (e) { alert(e.message); }
    };
}

// --- Stats ---
function renderForm(form, team) {
    if (!form.length) return `<div style="color:#7a8794;font-size:12px">Нет данных</div>`;
    return `<div class="form-row">` + form.map(f => {
        const cls = f.result === "W" ? "form-w" : f.result === "D" ? "form-d" : "form-l";
        const title = `${f.is_home ? "Дома" : "В гостях"} ${f.gf}:${f.ga} против ${f.opponent}`;
        return `<span class="form-item ${cls}" title="${escapeHtml(title)}">${f.result}</span>`;
    }).join("") + `</div>`;
}

async function loadStats(matchId) {
    const box = $("#stats-box");
    box.innerHTML = `<div class="empty-state">Загружаем статистику…</div>`;
    try {
        const data = await api(`/api/matches/${matchId}/stats`);
        const match = state.currentMatchData;

        const __fh = data.form_home;
        const __formArrH = Array.isArray(__fh) ? __fh : (__fh && __fh.matches) || [];
        const formHomeHtml = renderForm(__formArrH, match.home_team);
        const __fa = data.form_away;
        const __formArrA = Array.isArray(__fa) ? __fa : (__fa && __fa.matches) || [];
        const formAwayHtml = renderForm(__formArrA, match.away_team);

        const h2hHtml = data.h2h.length ? data.h2h.map(h => `
      <div class="h2h-item">
        <span>${escapeHtml(h.home_team)} <b>${h.home_score}:${h.away_score}</b> ${escapeHtml(h.away_team)}</span>
        <small>${formatKickoff(h.date)}</small>
      </div>
    `).join("") : `<div class="empty-state" style="padding:10px">Личных встреч пока нет</div>`;

        const tableHtml = data.table.length ? `
      <table class="league-table">
        <thead>
          <tr>
            <th>#</th><th>Команда</th><th>И</th><th>В</th><th>Н</th><th>П</th><th>Г</th><th>О</th>
          </tr>
        </thead>
        <tbody>
          ${data.table.map(t => {
            const highlight = (t.team === match.home_team || t.team === match.away_team) ? "highlight" : "";
            return `
              <tr class="${highlight}">
                <td>${t.position}</td>
                <td>${escapeHtml(t.team)}</td>
                <td>${t.played}</td>
                <td>${t.w}</td>
                <td>${t.d}</td>
                <td>${t.l}</td>
                <td>${t.gf}:${t.ga}</td>
                <td><b>${t.pts}</b></td>
              </tr>
            `;
        }).join("")}
        </tbody>
      </table>
    ` : `<div class="empty-state" style="padding:10px">В этой лиге пока нет завершённых матчей</div>`;

        box.innerHTML = `
      <div class="stats-section">
        <h4>Форма команд (последние 5 матчей)</h4>
        <div class="form-team">
          <div class="form-team-name">${escapeHtml(match.home_team)}</div>
          ${formHomeHtml}
        </div>
        <div class="form-team">
          <div class="form-team-name">${escapeHtml(match.away_team)}</div>
          ${formAwayHtml}
        </div>
        <div style="font-size:11px;color:#7a8794;margin-top:6px">
          W — победа, D — ничья, L — поражение. Наведите на значок — увидите счёт и соперника.
        </div>
      </div>

      <div class="stats-section">
        <h4>Личные встречи</h4>
        <div class="h2h-list">${h2hHtml}</div>
      </div>

      <div class="stats-section">
        <h4>Турнирная таблица «${escapeHtml(match.league || "—")}»</h4>
        <div style="overflow-x:auto">${tableHtml}</div>
      </div>
    `;
    } catch (e) {
        box.innerHTML = `<div class="empty-state">${escapeHtml(e.message)}</div>`;
    }
}

// --- Feed ---
async function loadFeed() {
    const box = $("#feed-box");
    if (!state.user) {
        box.innerHTML = "<div class='empty-state'>Войдите, чтобы видеть ленту прогнозов подписок.</div>";
        return;
    }
    try {
        const rows = await api("/api/feed");
        if (!rows.length) {
            box.innerHTML = `<div class='empty-state'>Подпишитесь на прогнозистов — и здесь появятся их прогнозы.<br>
        <button id='feed-to-leaderboard' class='btn-secondary' style='margin-top:10px'>К рейтингу</button></div>`;
            const btn = $("#feed-to-leaderboard");
            if (btn) btn.onclick = () => document.querySelector('nav button[data-tab="leaderboard"]').click();
            return;
        }
        box.innerHTML = rows.map(r => `
      <div class="feed-item">
        <div class="feed-head">
          <img class="msg-avatar user-link" data-user-id="${r.user_id}" src="${escapeHtml(r.avatar_url)}" alt="">
          <b class="user-link" data-user-id="${r.user_id}">${escapeHtml(r.username)}</b>
          <small style="color:#7a8794">прогноз на матч</small>
        </div>
        <div class="feed-body">
          <b>${escapeHtml(r.home_team)} — ${escapeHtml(r.away_team)}</b><br>
          Прогноз: <b>${r.pred_home}:${r.pred_away}</b> · Реально: <b>${r.home_score}:${r.away_score}</b>
          ${r.points > 0 ? `<span class="pred-points">+${r.points}</span>` : ""}
          <button class="feed-open-match btn-secondary" data-match-id="${r.match_id}" style="margin-left:8px">Открыть матч</button>
        </div>
      </div>
    `).join("");
        box.querySelectorAll(".feed-open-match").forEach(btn => {
            btn.onclick = async () => {
                const mid = Number(btn.dataset.matchId);
                const list = await api("/api/matches");
                const m = list.find(x => x.id === mid);
                document.querySelector('nav button[data-tab="matches"]').click();
                if (m) await openMatch(mid, m);
            };
        });
    } catch (e) {
        box.innerHTML = `<div class="empty-state">${escapeHtml(e.message)}</div>`;
    }
}

// --- Notifications ---
async function updateNotifBadge() {
    const badge = $("#notif-badge");
    if (!badge) return;
    if (!state.token) {
        badge.classList.add("hidden");
        return;
    }
    try {
        const data = await api("/api/notifications");
        badge.textContent = data.unread;
        badge.classList.toggle("hidden", data.unread === 0);
    } catch {
        badge.classList.add("hidden");
    }
}

async function loadNotifications() {
    const box = $("#notifications-box");
    if (!state.user) {
        box.innerHTML = "<div class='empty-state'>Войдите, чтобы видеть уведомления.</div>";
        return;
    }
    try {
        const data = await api("/api/notifications");
        if (!data.items.length) {
            box.innerHTML = "<div class='empty-state'>Пока нет уведомлений.</div>";
            return;
        }
        box.innerHTML = `
      <div style="margin-bottom:12px">
        <button id="notif-read-all" class="btn-secondary">✓ Прочитать все</button>
      </div>
      ${data.items.map(n => `
        <div class="notif-item ${n.is_read ? 'notif-read' : 'notif-unread'}" data-id="${n.id}" data-link="${escapeHtml(n.link)}">
          <div>${escapeHtml(n.text)}</div>
          <small>${formatKickoff(n.created_at)}</small>
        </div>
      `).join("")}
    `;
        const readAll = $("#notif-read-all");
        if (readAll) {
            readAll.onclick = async () => {
                try {
                    await api("/api/notifications/read-all", { method: "POST" });
                    loadNotifications();
                    updateNotifBadge();
                } catch (e) { alert(e.message); }
            };
        }
        box.querySelectorAll(".notif-item").forEach(el => {
            el.onclick = async () => {
                const id = Number(el.dataset.id);
                const link = el.dataset.link || "";
                try {
                    await api(`/api/notifications/${id}/read`, { method: "POST" });
                    updateNotifBadge();
                    el.classList.remove("notif-unread");
                    el.classList.add("notif-read");
                    if (link) {
                        if (link.startsWith("#match-")) {
                            const mid = Number(link.replace("#match-", ""));
                            const list = await api("/api/matches");
                            const m = list.find(x => x.id === mid);
                            document.querySelector('nav button[data-tab="matches"]').click();
                            if (m) await openMatch(mid, m);
                        } else if (link.startsWith("#user/")) {
                            const uid = Number(link.replace("#user/", ""));
                            openUserProfile(uid);
                        }
                    }
                } catch (e) { alert(e.message); }
            };
        });
        updateNotifBadge();
    } catch (e) {
        box.innerHTML = `<div class="empty-state">${escapeHtml(e.message)}</div>`;
    }
}

// --- Leaderboard + Leagues ---
async function loadLeaderboardTab() {
    await loadLeaderboard();
    await loadMyLeagues();
}

async function loadLeaderboard() {
    const box = $("#leaderboard-box");
    const rows = await api("/api/leaderboard/predictions");
    if (!rows.length) {
        box.innerHTML = "<div class='empty-state'>Пока никто не набрал очков. Сделайте прогноз на завершившийся матч — и очки появятся здесь.</div>";
        return;
    }
    box.innerHTML = rows.map((r, i) => `
    <div class="lb-row">
      <span class="lb-place">#${i + 1}</span>
      <img class="msg-avatar user-link" data-user-id="${r.user_id}" src="${escapeHtml(r.avatar_url)}" alt="">
      <b class="user-link" data-user-id="${r.user_id}">${escapeHtml(r.username)}</b>
      <span class="lb-points">${r.total_points} очк.</span>
      <span class="lb-detail">(${r.exact_count} точных, ${r.outcome_count} исходов)</span>
    </div>
  `).join("");
}

$("#new-league-btn").onclick = () => {
    if (!state.user) return alert("Войдите, чтобы создать лигу");
    if (!state.user.is_verified) return alert("Подтвердите email в профиле");
    $("#join-league-form").classList.add("hidden");
    $("#new-league-form").classList.remove("hidden");
};
$("#new-league-cancel").onclick = () => {
    $("#new-league-form").classList.add("hidden");
    $("#new-league-name").value = "";
};
$("#new-league-submit").onclick = async () => {
    try {
        const name = $("#new-league-name").value.trim();
        if (!name) return alert("Введите название");
        const res = await api("/api/leagues", {
            method: "POST",
            body: JSON.stringify({ name }),
        });
        $("#new-league-form").classList.add("hidden");
        $("#new-league-name").value = "";
        alert(`Лига создана! Код приглашения: ${res.code}\nПоделитесь им с друзьями.`);
        await loadMyLeagues();
        openLeague(res.id);
    } catch (e) { alert(e.message); }
};

$("#join-league-btn").onclick = () => {
    if (!state.user) return alert("Войдите, чтобы вступить");
    if (!state.user.is_verified) return alert("Подтвердите email в профиле");
    $("#new-league-form").classList.add("hidden");
    $("#join-league-form").classList.remove("hidden");
};
$("#join-league-cancel").onclick = () => {
    $("#join-league-form").classList.add("hidden");
    $("#join-league-code").value = "";
};
$("#join-league-submit").onclick = async () => {
    try {
        const code = $("#join-league-code").value.trim().toUpperCase();
        if (!code) return alert("Введите код");
        const res = await api("/api/leagues/join", {
            method: "POST",
            body: JSON.stringify({ code }),
        });
        $("#join-league-form").classList.add("hidden");
        $("#join-league-code").value = "";
        if (res.already) alert("Вы уже в этой лиге");
        else alert(`Вы вступили в лигу «${res.name}»`);
        await loadMyLeagues();
        openLeague(res.id);
    } catch (e) { alert(e.message); }
};

async function loadMyLeagues() {
    const box = $("#my-leagues");
    if (!state.user) {
        box.innerHTML = "<div class='empty-state'>Войдите, чтобы видеть свои лиги.</div>";
        return;
    }
    const list = await api("/api/leagues/my");
    if (!list.length) {
        box.innerHTML = "<div class='empty-state'>У вас пока нет лиг. Создайте свою или вступите по коду.</div>";
        return;
    }
    box.innerHTML = list.map(l => `
    <div class="league-card" data-id="${l.id}">
      <b>${escapeHtml(l.name)}</b>
      <span class="league-code">Код: ${escapeHtml(l.code)}</span>
      <span class="league-members">${l.members_count} участн.</span>
    </div>
  `).join("");
    box.querySelectorAll(".league-card").forEach(el => {
        el.onclick = () => openLeague(Number(el.dataset.id));
    });
}

async function openLeague(id) {
    state.currentLeague = id;
    const detail = $("#league-detail");
    try {
        const data = await api(`/api/leagues/${id}`);
        const lbHtml = data.leaderboard.length ? data.leaderboard.map((r, i) => `
      <div class="lb-row">
        <span class="lb-place">#${i + 1}</span>
        <img class="msg-avatar user-link" data-user-id="${r.user_id}" src="${escapeHtml(r.avatar_url)}" alt="">
        <b class="user-link" data-user-id="${r.user_id}">${escapeHtml(r.username)}</b>
        <span class="lb-points">${r.total_points} очк.</span>
        <span class="lb-detail">(${r.exact_count} точных, ${r.outcome_count} исходов)</span>
      </div>
    `).join("") : "<div class='empty-state'>Пока никто не набрал очков в этой лиге.</div>";

        const isOwner = state.user && state.user.id === data.created_by;
        const actions = [];
        if (data.is_member && data.code) {
            actions.push(`<button id="copy-code-btn" class="btn-secondary">📋 Скопировать код: ${escapeHtml(data.code)}</button>`);
        }
        if (data.is_member && !isOwner) {
            actions.push(`<button id="leave-league-btn" class="btn-secondary">Покинуть лигу</button>`);
        }
        if (isOwner) {
            actions.push(`<button id="delete-league-btn" class="btn-danger">Удалить лигу</button>`);
        }
        if (!data.is_member) {
            actions.push(`<span style="color:#7a8794">Вы не состоите в этой лиге</span>`);
        }

        detail.classList.remove("hidden");
        detail.innerHTML = `
      <div class="league-detail-head">
        <h3>🎲 ${escapeHtml(data.name)}</h3>
        <div class="league-actions">${actions.join("")}</div>
      </div>
      <h4 style="margin:16px 0 8px">Рейтинг лиги (${data.members_count} участн.)</h4>
      <div>${lbHtml}</div>
    `;

        const copyBtn = $("#copy-code-btn");
        if (copyBtn) {
            copyBtn.onclick = async () => {
                try {
                    await navigator.clipboard.writeText(data.code);
                    copyBtn.textContent = "✅ Код скопирован";
                    setTimeout(() => { copyBtn.textContent = `📋 Скопировать код: ${data.code}`; }, 1500);
                } catch { alert("Код: " + data.code); }
            };
        }
        const leaveBtn = $("#leave-league-btn");
        if (leaveBtn) {
            leaveBtn.onclick = async () => {
                if (!confirm("Покинуть лигу?")) return;
                try {
                    await api(`/api/leagues/${id}/leave`, { method: "POST" });
                    detail.classList.add("hidden");
                    loadMyLeagues();
                } catch (e) { alert(e.message); }
            };
        }
        const deleteBtn = $("#delete-league-btn");
        if (deleteBtn) {
            deleteBtn.onclick = async () => {
                if (!confirm("Удалить лигу навсегда? Участники потеряют к ней доступ.")) return;
                try {
                    await api(`/api/leagues/${id}`, { method: "DELETE" });
                    detail.classList.add("hidden");
                    loadMyLeagues();
                } catch (e) { alert(e.message); }
            };
        }
    } catch (e) {
        detail.innerHTML = `<div class='empty-state'>${escapeHtml(e.message)}</div>`;
    }
}

// --- Communities ---
$("#new-community-btn").onclick = () => {
    if (!state.user) return alert("Войдите, чтобы создать сообщество");
    if (!state.user.is_verified) return alert("Подтвердите email в профиле");
    $("#new-community-form").classList.remove("hidden");
};
$("#new-comm-cancel").onclick = () => {
    $("#new-community-form").classList.add("hidden");
    $("#new-comm-name").value = "";
    $("#new-comm-desc").value = "";
};
$("#new-comm-submit").onclick = async () => {
    try {
        const name = $("#new-comm-name").value.trim();
        if (!name) return alert("Введите название");
        const res = await api("/api/communities", {
            method: "POST",
            body: JSON.stringify({ name, description: $("#new-comm-desc").value }),
        });
        $("#new-comm-name").value = "";
        $("#new-comm-desc").value = "";
        $("#new-community-form").classList.add("hidden");
        showNewAchievements(res.new_achievements);
        loadCommunities();
    } catch (e) { alert(e.message); }
};

async function loadCommunities() {
    const list = await api("/api/communities");
    const box = $("#community-list");
    if (!list.length) {
        box.innerHTML = "<div class='empty-state'>Сообществ пока нет. Создайте первое!</div>";
        return;
    }
    box.innerHTML = list.map(c => `
    <div class="community-card" data-id="${c.id}">
      <b>${escapeHtml(c.name)}</b>
      <div>${escapeHtml(c.description)}</div>
    </div>`).join("");
    box.querySelectorAll(".community-card").forEach(el => {
        el.onclick = () => {
            const id = Number(el.dataset.id);
            openCommunity(id, list.find(x => x.id === id));
        };
    });
}

async function openCommunity(id, comm) {
    state.currentCommunity = id;
    $("#comm-title").textContent = comm.name;
    $("#community-detail").classList.remove("hidden");
    const posts = await api(`/api/communities/${id}/posts`);
    const box = $("#comm-posts");
    box.innerHTML = posts.length ? posts.map(p => `
    <div class="post">
      <div class="post-head">
        ${p.avatar_url ? `<img class="msg-avatar user-link" data-user-id="${p.user_id || ""}" src="${escapeHtml(p.avatar_url)}">` : ""}
        <b>${escapeHtml(p.title)}</b>
        <small>— <span class="user-link" data-user-id="${p.user_id || ""}" style="cursor:pointer;color:#6aa7ff">${escapeHtml(p.username)}</span></small>
      </div>
      <div>${escapeHtml(p.body)}</div>
    </div>`).join("") : "<i>Пока пусто. Будьте первым!</i>";
}

$("#post-send").onclick = async () => {
    if (!state.token) return alert("Нужно войти");
    try {
        await api(`/api/communities/${state.currentCommunity}/posts`, {
            method: "POST",
            body: JSON.stringify({
                title: $("#post-title").value,
                body: $("#post-body").value,
            }),
        });
        $("#post-title").value = "";
        $("#post-body").value = "";
        openCommunity(state.currentCommunity, { name: $("#comm-title").textContent });
    } catch (e) { alert(e.message); }
};

// --- Profile ---
function openUserProfile(userId) {
    if (!userId) return;
    if (state.user && userId === state.user.id) {
        document.querySelector('nav button[data-tab="profile"]').click();
        return;
    }
    document.querySelectorAll("nav button").forEach(b => b.classList.remove("active"));
    document.querySelector('nav button[data-tab="profile"]').classList.add("active");
    document.querySelectorAll("main > section").forEach(s => s.classList.add("hidden"));
    $("#tab-profile").classList.remove("hidden");
    state.viewProfileId = userId;
    loadProfile(userId);
}

async function loadProfile(userId = null) {
    const box = $("#profile-box");
    if (!state.user) {
        box.innerHTML = "<p>Войдите, чтобы увидеть профиль.</p>";
        return;
    }
    const targetId = userId || state.user.id;
    const isSelf = targetId === state.user.id;

    let myPremium = { active: false };
    let premiumStatusHtml = '<p style="color:white;margin:8px 0;">❌ Не активен</p>';
    if (isSelf) {
        try { myPremium = await api("/api/premium/status"); } catch { }
        premiumStatusHtml = myPremium.active
            ? `<p style="color:white;margin:8px 0;">✅ Активен до ${new Date(myPremium.expires_at).toLocaleDateString()} (${myPremium.days_left} дн.)</p>`
            : '<p style="color:white;margin:8px 0;">❌ Не активен</p>';
    }

    let u, me;
    try {
        u = await api(`/api/users/${targetId}`);
        me = isSelf ? await api("/api/me") : null;
    } catch (e) {
            let myPremium = { active: false };
    if (isSelf) {
        try { myPremium = await api("/api/premium/status"); } catch { }
    }
    const premiumStatusHtml = myPremium.active
        ? `<p style="color:white;margin:8px 0;">✅ Активен до ${new Date(myPremium.expires_at).toLocaleDateString()} (${myPremium.days_left} дн.)</p>`
        : `<p style="color:white;margin:8px 0;">❌ Не активен</p>`;

box.innerHTML = `<div class="empty-state">${escapeHtml(e.message)}</div>`;
        return;
    }

    let followInfo = { followers_count: 0, following_count: 0, is_following: false, is_self: isSelf };
    try {
        followInfo = await api(`/api/users/${targetId}/follow-info`);
    } catch { }

    let premiumInfo = { active: false };
    try {
        premiumInfo = await api(`/api/premium/check/${targetId}`);
    } catch { }
    const premiumBadge = premiumInfo.premium ? '<span class="premium-badge" title="Премиум">👑</span>' : '';

    const followBtnHtml = !isSelf ? `
    <button id="follow-btn" class="follow-btn ${followInfo.is_following ? 'btn-secondary' : ''}">
      ${followInfo.is_following ? "✓ Подписан" : "+ Подписаться"}
    </button>
  ` : "";

    let verifyBlock = "";
    if (isSelf && me && !me.is_verified) {
        verifyBlock = `
      <div class="warn-box">
        <b>⚠️ Email не подтверждён</b>
        <p>Без подтверждения нельзя писать в чат, прогнозировать и голосовать.</p>
        <input id="prof-code" placeholder="6 цифр" maxlength="6" style="width:80px">
        <button id="prof-verify">Подтвердить</button>
        <button id="prof-resend">Отправить код ещё раз</button>
      </div>
    `;
    }

    const achHtml = u.achievements.map(a => `
    <div class="ach-card ${a.unlocked ? "ach-unlocked" : "ach-locked"}" title="${escapeHtml(a.description)}">
      <div class="ach-icon">${a.icon}</div>
      <div class="ach-name">${escapeHtml(a.name)}</div>
    </div>
  `).join("");

    const rd = u.reputation_details || {};
    const repDetails = `
    <details style="margin-top:8px">
      <summary style="cursor:pointer;color:#8fa0b0;font-size:13px">Как считается репутация ⭐ ${u.reputation}?</summary>
      <div style="font-size:12px;color:#a0a8b4;padding:8px 0;line-height:1.7">
        старт: +10<br>
        сообщений: ${rd.messages || 0} × 1 = +${rd.messages || 0}<br>
        лайков получено: ${rd.likes || 0} × 2 = +${(rd.likes || 0) * 2}<br>
        точных прогнозов: ${rd.pred_exact || 0} × 3 = +${(rd.pred_exact || 0) * 3}<br>
        верных исходов: ${rd.pred_outcome || 0} × 1 = +${rd.pred_outcome || 0}<br>
        скрытых сообщений: ${rd.hidden_messages || 0} × 3 = −${(rd.hidden_messages || 0) * 3}<br>
        банов: ${rd.bans || 0} × 5 = −${(rd.bans || 0) * 5}<br>
        недель на сайте: ${rd.age_weeks || 0} = +${rd.age_weeks || 0}
      </div>
    </details>
  `;

    const predStatsHtml = u.pred_count > 0 ? `
    <p>Точность прогнозов: <b>${u.pred_accuracy}%</b>${u.pred_count < 3 ? ' <small style="color:#7a8794">(мало данных)</small>' : ''}</p>
  ` : "";

    const bestPredHtml = u.best_prediction ? `
    <p>Лучший прогноз: <b>${escapeHtml(u.best_prediction.home_team)} ${u.best_prediction.home_score}:${u.best_prediction.away_score} ${escapeHtml(u.best_prediction.away_team)}</b></p>
  ` : "";

    const selfEditors = isSelf ? `
      <div class="avatar-controls">
        <label for="avatar-file">Загрузить аватарку (JPG/PNG/WEBP/GIF, до 2 МБ):</label>
        <input type="file" id="avatar-file" accept="image/jpeg,image/png,image/webp,image/gif">
        <button id="avatar-delete">Сбросить (вернуть Gravatar)</button>
      </div>

      ${verifyBlock}

      <div class="premium-section" style="margin:20px 0;padding:16px;background:linear-gradient(135deg,#667eea 0%,#764ba2 100%);border-radius:12px;">
        <h4 style="margin:0 0 12px 0;color:white;">👑 Премиум-аккаунт</h4>
        <p style="margin:0 0 12px 0;color:white;font-size:14px;">Отключи рекламу и получи расширенную статистику</p>
        <div id="premium-status">${premiumStatusHtml}</div>
        <button id="premium-monthly" style="margin:4px;background:white;color:#667eea;">30 дней — $2.99</button>
        <button id="premium-yearly" style="margin:4px;background:white;color:#667eea;">365 дней — $29.99</button>
        <button id="premium-cancel" style="margin:4px;background:#f44336;color:white;display:none;">Отменить</button>
      </div>

      <label>Описание профиля:</label><br>
      <textarea id="bio-input" rows="3" style="width:100%;max-width:500px">${escapeHtml(me.bio || "")}</textarea><br>
      <button id="bio-save">Сохранить описание</button>

      <hr style="margin:20px 0;border-color:#222">
      <label>
        <input type="checkbox" id="spoiler-toggle" ${me.spoiler_free ? "checked" : ""}>
        Режим «без спойлеров» (скрывать счёт в списке матчей)
      </label>
  ` : (u.bio ? `<p style="margin-top:16px"><i>${escapeHtml(u.bio)}</i></p>` : "");

    const backBtn = !isSelf ? `<button id="back-to-me" class="btn-secondary" style="margin-bottom:12px">← Вернуться в свой профиль</button>` : "";

    box.innerHTML = `
    ${backBtn}
    <div class="profile-card">
      <div class="profile-head">
        <img id="prof-avatar" class="profile-avatar" src="${escapeHtml(u.avatar_url)}?t=${Date.now()}" alt="">
        <div>
          <h3>${escapeHtml(u.username)} ${u.is_verified ? "✅" : "⚠️"} ${premiumBadge}</h3>
          <p>Роль: <b>${ROLE_LABEL[u.role] || u.role}</b></p>
          <p>Любимый клуб: <b id="fav-club-link" class="${u.favorite_club ? 'club-link' : ''}">${escapeHtml(u.favorite_club || "—")}</b></p>
          <p>Репутация: ⭐ ${u.reputation}</p>
          <p>Подписчиков: <b>${followInfo.followers_count}</b> · Подписан на: <b>${followInfo.following_count}</b></p>
          ${followBtnHtml}
          ${repDetails}
          <p>Сообщений: <b>${u.messages_count}</b> · Постов: <b>${u.posts_count}</b></p>
          <p>Прогнозов: <b>${u.pred_count}</b> · Очков: <b>${u.pred_points}</b> · Точных: <b>${u.pred_exact}</b></p>
          ${predStatsHtml}
          ${bestPredHtml}
        </div>
      </div>

      <h4>🏅 Достижения <small style="color:#888">(${u.achievements_unlocked} из ${u.achievements_total})</small></h4>
      <div class="ach-grid">${achHtml}</div>

      ${selfEditors}
    </div>
  `;

  // Обработчики кнопок премиума
  if (isSelf) {
    const monthlyBtn = document.getElementById('premium-monthly');
    const yearlyBtn = document.getElementById('premium-yearly');
    const cancelBtn = document.getElementById('premium-cancel');
    
    if (monthlyBtn) monthlyBtn.onclick = () => activatePremium('monthly');
    if (yearlyBtn) yearlyBtn.onclick = () => activatePremium('yearly');
    if (cancelBtn && myPremium.active) {
      cancelBtn.style.display = 'inline-block';
      cancelBtn.onclick = () => cancelPremium();
    }
  }

    const backBtnEl = $("#back-to-me");
    if (backBtnEl) {
        backBtnEl.onclick = () => {
            state.viewProfileId = null;
            loadProfile(null);
        };
    }

    const followBtn = $("#follow-btn");
    if (followBtn) {
        followBtn.onclick = async () => {
            try {
                const res = await api(`/api/users/${targetId}/follow`, { method: "POST" });
                followBtn.textContent = res.following ? "✓ Подписан" : "+ Подписаться";
                followBtn.classList.toggle("btn-secondary", res.following);
                // Обновить счётчики
                const fresh = await api(`/api/users/${targetId}/follow-info`);
                const cnt = document.querySelector("#profile-box .profile-head p:nth-of-type(5) b");
                // проще перезагрузить профиль
                loadProfile(targetId);
            } catch (e) { alert(e.message); }
        };
    }

    const favLink = $("#fav-club-link");
    if (favLink && u.favorite_club) {
        favLink.onclick = () => {
            document.querySelector('nav button[data-tab="matches"]').click();
            setFilter("club");
        };
    }

    if (!isSelf) return;

    $("#avatar-file").onchange = async (e) => {
        const file = e.target.files[0];
        if (!file) return;
        const fd = new FormData();
        fd.append("file", file);
        try {
            const res = await fetch("/api/me/avatar", {
                method: "POST",
                headers: { Authorization: "Bearer " + state.token },
                body: fd,
            });
            const data = await res.json().catch(() => ({}));
            if (!res.ok) throw new Error(data.detail || "Ошибка загрузки");
            $("#prof-avatar").src = data.avatar_url + "?t=" + Date.now();
            state.user.avatar_url = data.avatar_url;
            renderAuth();
            alert("Аватарка обновлена");
        } catch (err) { alert(err.message); }
    };

    $("#avatar-delete").onclick = async () => {
        try {
            await api("/api/me/avatar", { method: "DELETE" });
            alert("Аватарка сброшена. Используется Gravatar.");
            state.user = await api("/api/me");
            renderAuth();
            loadProfile(null);
        } catch (e) { alert(e.message); }
    };

    if (me && !me.is_verified) {
        $("#prof-verify").onclick = async () => {
            try {
                const res = await api("/api/verify-email", {
                    method: "POST",
                    body: JSON.stringify({ code: $("#prof-code").value }),
                });
                state.user = await api("/api/me");
                renderAuth();
                showNewAchievements(res.new_achievements);
                loadProfile(null);
            } catch (e) { alert(e.message); }
        };
        $("#prof-resend").onclick = async () => {
            try {
                await api("/api/me/resend-code", { method: "POST" });
                alert("Код отправлен повторно (смотрите терминал сервера)");
            } catch (e) { alert(e.message); }
        };
    }

    $("#bio-save").onclick = async () => {
        try {
            await api("/api/me/bio", {
                method: "POST",
                body: JSON.stringify({ bio: $("#bio-input").value }),
            });
            alert("Сохранено");
        } catch (e) { alert(e.message); }
    };
    $("#spoiler-toggle").onchange = async (e) => {
        try {
            const res = await api("/api/me/spoiler", {
                method: "POST",
                body: JSON.stringify({ enabled: e.target.checked }),
            });
            state.user.spoiler_free = res.spoiler_free;
            loadMatches();
        } catch (err) { alert(err.message); }
    };
}

// --- Admin ---
async function loadAdmin() {
    if (!state.user || state.user.role !== "admin") return;

    const [reports, users] = await Promise.all([
        api("/api/admin/reports"),
        api("/api/admin/users"),
    ]);

    const reportsBox = $("#admin-reports");
    reportsBox.innerHTML = reports.length ? reports.map(r => `
    <div class="admin-report ${r.is_hidden ? "hidden-msg" : ""}">
      <div>
        <b>${escapeHtml(r.username)}</b> (жалоб: ${r.report_count}): ${escapeHtml(r.text)}
        ${r.is_hidden ? " <span class='badge badge-hidden'>СКРЫТО</span>" : ""}
      </div>
      <div class="admin-actions">
        ${r.is_hidden
            ? `<button data-act="show" data-id="${r.id}" class="btn-secondary">Показать</button>`
            : `<button data-act="hide" data-id="${r.id}">Скрыть</button>`}
      </div>
    </div>
  `).join("") : "<i>Жалоб нет</i>";

    reportsBox.querySelectorAll("button").forEach(btn => {
        btn.onclick = async () => {
            const id = btn.dataset.id;
            const act = btn.dataset.act;
            try {
                await api(`/api/admin/messages/${id}/${act}`, { method: "POST" });
                loadAdmin();
            } catch (e) { alert(e.message); }
        };
    });

    const usersBox = $("#admin-users");
    usersBox.innerHTML = users.map(u => `
    <div class="admin-user">
      <div>
        <b>${escapeHtml(u.username)}</b> · ${ROLE_LABEL[u.role] || u.role} · ⭐ ${u.reputation}
        ${u.is_banned ? `<span class="badge badge-banned">ЗАБАНЕН${u.is_permanent_ban ? " навсегда" : (u.ban_until ? ` до ${new Date(u.ban_until).toLocaleString()}` : "")}</span>` : ""}
      </div>
      <div class="admin-actions">
        ${u.is_banned
            ? `<button data-act="unban" data-id="${u.id}" class="btn-secondary">Разбанить</button>`
            : (u.role !== "admin" ? `<button data-act="ban" data-id="${u.id}" class="btn-danger">Забанить</button>` : "")}
      </div>
    </div>
  `).join("");

    usersBox.querySelectorAll("button").forEach(btn => {
        btn.onclick = async () => {
            const id = btn.dataset.id;
            const act = btn.dataset.act;
            if (act === "unban") {
                if (!confirm("Разбанить?")) return;
                try { await api(`/api/admin/users/${id}/unban`, { method: "POST" }); loadAdmin(); }
                catch (e) { alert(e.message); }
            } else if (act === "ban") {
                const daysStr = prompt("На сколько дней? (пусто = навсегда, число = дни)");
                if (daysStr === null) return;
                const days = daysStr.trim() === "" ? null : Number(daysStr);
                if (days !== null && (isNaN(days) || days <= 0)) return alert("Некорректное число дней");
                const reason = prompt("Причина бана:", "Нарушение правил") || "";
                try {
                    await api(`/api/admin/users/${id}/ban`, {
                        method: "POST",
                        body: JSON.stringify({ days, reason }),
                    });
                    loadAdmin();
                } catch (e) { alert(e.message); }
            }
        };
    });
}

// --- Global user-link handler ---
document.addEventListener("click", (e) => {
    const ul = e.target.closest(".user-link");
    if (ul && ul.dataset.userId) {
        const uid = Number(ul.dataset.userId);
        if (uid && (!state.user || uid !== state.user.id)) {
            e.preventDefault();
            openUserProfile(uid);
        }
    }
});

async function autoRefresh() {
    if (!state.token) return;
    try {
        const list = await loadMatches();
        if (state.currentMatch) {
            const match = list.find(m => m.id === state.currentMatch);
            if (match) {
                state.currentMatchData = match;
                renderMatchHeader(match);
            }
        }
        const fresh = await api("/api/me");
        if (fresh.reputation !== state.user.reputation || fresh.role !== state.user.role) {
            state.user = fresh;
            renderAuth();
        }
        updateNotifBadge();
    } catch (e) {
        console.warn("auto-refresh failed:", e);
    }
}
setInterval(autoRefresh, 30000);

(async () => {
    $("#filter-top").classList.toggle("active", state.filter === "top");
    $("#filter-all").classList.toggle("active", state.filter === "all");
    const clubBtn = $("#filter-club");
    if (clubBtn) clubBtn.classList.toggle("active", state.filter === "club");

    if (state.token) {
        try {
            state.user = await api("/api/me");
        } catch {
            setAuth(null, null);
        }
    }
    renderAuth();
    updateNotifBadge();
    loadTeams();
    const list = await loadMatches();

    // Открыть матч из deep-link (#match-123)
    const hashMatch = location.hash.match(/^#match-(\d+)$/);
    if (hashMatch) {
        const id = Number(hashMatch[1]);
        const match = list.find(m => m.id === id);
        if (match) {
            try { await openMatch(id, match); } catch (e) { console.warn(e); }
        }
    }
    // Открыть чужой профиль из deep-link (#user/123)
    const hashUser = location.hash.match(/^#user\/(\d+)$/);
    if (hashUser) {
        const uid = Number(hashUser[1]);
        if (state.user && uid !== state.user.id) {
            openUserProfile(uid);
        }
    }

    if ("serviceWorker" in navigator) {
        if (location.hostname === "127.0.0.1" || location.hostname === "localhost") {
            navigator.serviceWorker.getRegistrations().then((rs) => {
                rs.forEach((r) => r.unregister());
            });
        } else {
            window.addEventListener("load", () => {
                navigator.serviceWorker.register("/sw.js").catch(console.error);
            });
        }
    }
})();
// Делегированный обработчик кликов по названиям команд
document.addEventListener('click', function(e) {
    const teamNameEl = e.target.closest('.team-name');
    if (teamNameEl && teamNameEl.closest('.match-card')) {
        e.stopPropagation();
        const matchCard = teamNameEl.closest('.match-card');
        const matchId = Number(matchCard.dataset.id);
        
        // Определяем, на какую команду кликнули
        const isHome = teamNameEl.closest('.match-home');
        const match = state.matches?.find(m => m.id === matchId);
        
        if (match) {
            const teamName = isHome ? match.home_team : match.away_team;
            if (teamName && typeof openTeamPage === 'function') {
                openTeamPage(teamName);
            }
        }
    }
});
