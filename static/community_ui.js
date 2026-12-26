
(function() {
  const token = () => localStorage.getItem('token') || localStorage.getItem('access_token');

  async function api(url, opts = {}) {
    const t = token();
    const headers = Object.assign({'Content-Type': 'application/json'}, opts.headers || {});
    if (t) headers['Authorization'] = 'Bearer ' + t;
    const r = await fetch(url, Object.assign({}, opts, {headers}));
    if (!r.ok) throw new Error('API ' + r.status);
    return r.json();
  }

  async function loadPostMeta(card, postId) {
    try {
      const [likes, comments] = await Promise.all([
        api(`/api/posts/${postId}/likes`).catch(() => ({likes: 0})),
        api(`/api/posts/${postId}/comments`).catch(() => [])
      ]);
      const likeBtn = card.querySelector('.fz-post-like');
      const commentCount = card.querySelector('.fz-post-comment-count');
      const commentsBox = card.querySelector('.fz-post-comments-list');
      if (likeBtn) likeBtn.textContent = `❤️ ${likes.likes || 0}`;
      if (commentCount) commentCount.textContent = `💬 ${comments.length}`;
      if (commentsBox) {
        commentsBox.innerHTML = comments.map(c => `<div class="fz-post-comment"><b>${c.username}</b>: ${c.text}</div>`).join('');
      }
    } catch (_) {}
  }

  function enhancePost(card) {
    if (card.dataset.fzPostReady) return;
    let postId = card.dataset.postId || card.dataset.id;
    if (!postId) {
      const btn = card.querySelector('[data-post-id], button');
      if (btn && btn.dataset.postId) postId = btn.dataset.postId;
      else {
        const m = (card.id || '').match(/\d+/);
        if (m) postId = m[0];
      }
    }
    if (!postId) return;
    card.dataset.fzPostReady = '1';
    card.dataset.postId = postId;

    const actions = document.createElement('div');
    actions.className = 'fz-post-actions';
    actions.innerHTML = `
      <button class="fz-post-btn fz-post-like" type="button">❤️</button>
      <button class="fz-post-btn fz-post-comment-toggle" type="button">💬 <span class="fz-post-comment-count">0</span></button>
    `;
    card.appendChild(actions);

    const box = document.createElement('div');
    box.className = 'fz-post-comments';
    box.innerHTML = `
      <div class="fz-post-comments-list"></div>
      <div class="fz-comment-form">
        <input class="fz-comment-input" placeholder="Комментарий..." maxlength="1000">
        <button class="fz-comment-send" type="button">Отправить</button>
      </div>
    `;
    box.style.display = 'none';
    card.appendChild(box);

    actions.querySelector('.fz-post-like').onclick = async (e) => {
      e.stopPropagation();
      if (!token()) return alert('Войди в аккаунт');
      try {
        const res = await api(`/api/posts/${postId}/like`, {method: 'POST', body: '{}'});
        const b = e.currentTarget;
        b.classList.toggle('liked', res.liked);
        b.textContent = `❤️ ${res.likes}`;
      } catch (_) {}
    };

    actions.querySelector('.fz-post-comment-toggle').onclick = (e) => {
      e.stopPropagation();
      box.style.display = box.style.display === 'none' ? 'block' : 'none';
    };

    box.querySelector('.fz-comment-send').onclick = async () => {
      if (!token()) return alert('Войди в аккаунт');
      const inp = box.querySelector('.fz-comment-input');
      const text = inp.value.trim();
      if (!text) return;
      try {
        await api(`/api/posts/${postId}/comments`, {method: 'POST', body: JSON.stringify({text})});
        inp.value = '';
        await loadPostMeta(card, postId);
      } catch (_) {}
    };

    loadPostMeta(card, postId);
  }

  function moveStreakToProfile() {
    const floating = document.getElementById('fz-streak-badge');
    if (floating) floating.remove();
    const t = token();
    if (!t) return;
    const profileArea = document.querySelector('#profile, .profile, [data-tab="profile"]');
    if (!profileArea || profileArea.querySelector('.fz-streak-inline')) return;
    api('/api/streak/me').then(data => {
      const pill = document.createElement('div');
      pill.className = 'fz-streak-inline';
      pill.innerHTML = `🔥 Серия: <b>${data.current_streak}</b> дн. · ⭐ Репутация: <b>${data.reputation}</b>`;
      profileArea.prepend(pill);
    }).catch(() => {});
  }

  const obs = new MutationObserver(() => {
    document.querySelectorAll('.post, .post-card, .feed-post, [data-post-id]').forEach(enhancePost);
    moveStreakToProfile();
  });
  obs.observe(document.body, {childList: true, subtree: true});
})();
