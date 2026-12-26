
(function() {
  const EMOJIS = ['🔥', '😂', '💔', '👏'];
  const token = () => localStorage.getItem('token') || localStorage.getItem('access_token');

  async function sendReaction(msgId, emoji) {
    const t = token();
    if (!t) return alert('Войди, чтобы ставить реакции');
    await fetch(`/api/messages/${msgId}/react`, {
      method: 'POST',
      headers: {'Content-Type': 'application/json', 'Authorization': 'Bearer ' + t},
      body: JSON.stringify({emoji})
    });
  }

  function attachBar(el, msgId) {
    if (el.dataset.fzReactReady) return;
    el.dataset.fzReactReady = '1';
    const bar = document.createElement('div');
    bar.className = 'fz-react-bar';
    EMOJIS.forEach(em => {
      const b = document.createElement('button');
      b.className = 'fz-react-btn';
      b.textContent = em;
      b.onclick = (e) => { e.stopPropagation(); sendReaction(msgId, em); };
      bar.appendChild(b);
    });
    el.appendChild(bar);
  }

  const obs = new MutationObserver(() => {
    document.querySelectorAll('[data-message-id], [data-msg-id], .message, .msg').forEach(el => {
      const id = el.dataset.messageId || el.dataset.msgId || (el.id.match(/\d+/) || [])[0];
      if (id) attachBar(el, id);
    });
  });
  obs.observe(document.body, {childList: true, subtree: true});
})();
