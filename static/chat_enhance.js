
(function() {
  const EMOJIS = ['🔥', '😂', '💔', '👏'];
  const token = () => localStorage.getItem('token') || localStorage.getItem('access_token');
  let replyTargetId = null;
  let replyTargetText = '';

  // Подсветка @username
  function highlightMentions(root) {
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, null);
    const nodes = [];
    while (walker.nextNode()) nodes.push(walker.currentNode);
    nodes.forEach(node => {
      if (node.parentElement && (node.parentElement.tagName === 'SCRIPT' || node.parentElement.tagName === 'STYLE')) return;
      if (node.nodeValue && node.nodeValue.includes('@')) {
        const span = document.createElement('span');
        span.innerHTML = node.nodeValue.replace(/(@[a-zA-Z0-9_]+)/g, '<span class="fz-mention">$1</span>');
        node.parentNode.replaceChild(span, node);
      }
    });
  }

  async function fetchReactions(msgId, container) {
    try {
      const r = await fetch(`/api/messages/${msgId}/reactions`);
      const data = await r.json();
      let pills = container.querySelector('.fz-react-pills');
      if (!pills) {
        pills = document.createElement('span');
        pills.className = 'fz-react-pills';
        container.appendChild(pills);
      }
      pills.innerHTML = data.map(x => `<span class="fz-react-pill">${x.emoji} ${x.count}</span>`).join('');
    } catch (_) {}
  }

  async function sendReaction(msgId, emoji, container) {
    const t = token();
    if (!t) return alert('Войди в аккаунт, чтобы ставить реакции');
    await fetch(`/api/messages/${msgId}/react`, {
      method: 'POST',
      headers: {'Content-Type': 'application/json', 'Authorization': 'Bearer ' + t},
      body: JSON.stringify({emoji})
    });
    fetchReactions(msgId, container);
  }

  function showReplyPreview(text) {
    const box = document.getElementById('fz-reply-preview');
    if (!box) return;
    box.classList.add('active');
    box.querySelector('.fz-reply-text').textContent = 'Ответ: ' + text.slice(0, 50);
  }

  function hideReplyPreview() {
    const box = document.getElementById('fz-reply-preview');
    if (box) box.classList.remove('active');
    replyTargetId = null;
  }

  // Находим элементы сообщений в родном чате
  function enhanceMessage(el) {
    if (el.dataset.fzEnhanced) return;
    const text = el.innerText || '';
    if (!text.trim()) return;

    // Ищем ID сообщения (из data-атрибутов или id)
    let msgId = el.dataset.messageId || el.dataset.msgId || el.dataset.id;
    if (!msgId) {
      const likeBtn = el.querySelector('[data-like], .like-btn, button');
      if (likeBtn && likeBtn.dataset.id) msgId = likeBtn.dataset.id;
      else {
        const m = (el.id || '').match(/\d+/);
        if (m) msgId = m[0];
      }
    }
    if (!msgId) return;

    el.dataset.fzEnhanced = '1';
    el.dataset.messageId = msgId;

    highlightMentions(el);

    const actions = document.createElement('div');
    actions.className = 'fz-msg-actions';

    EMOJIS.forEach(em => {
      const b = document.createElement('button');
      b.className = 'fz-react-btn';
      b.type = 'button';
      b.textContent = em;
      b.onclick = (e) => { e.stopPropagation(); sendReaction(msgId, em, actions); };
      actions.appendChild(b);
    });

    const replyBtn = document.createElement('button');
    replyBtn.className = 'fz-reply-btn';
    replyBtn.type = 'button';
    replyBtn.textContent = '↩ Ответить';
    replyBtn.onclick = (e) => {
      e.stopPropagation();
      replyTargetId = msgId;
      replyTargetText = text;
      showReplyPreview(text);
      const input = document.querySelector('input[placeholder*="Сообщение"], textarea[placeholder*="Сообщение"], #chat-input, .chat-input');
      if (input) input.focus();
    };
    actions.appendChild(replyBtn);

    el.appendChild(actions);
    fetchReactions(msgId, actions);
  }

  // Наблюдаем за чатом и полем ввода
  const obs = new MutationObserver(() => {
    document.querySelectorAll('.msg, .message, .chat-msg, [class*="message"]').forEach(el => {
      if (el.querySelector('.fz-msg-actions')) return;
      enhanceMessage(el);
    });

    // Подготавливаем баннер ответа возле поля ввода
    const input = document.querySelector('input[placeholder*="Сообщение"], textarea[placeholder*="Сообщение"], #chat-input, .chat-input');
    if (input && input.parentElement && !document.getElementById('fz-reply-preview')) {
      const prev = document.createElement('div');
      prev.id = 'fz-reply-preview';
      prev.className = 'fz-reply-preview';
      prev.innerHTML = '<span class="fz-reply-text"></span><button class="fz-reply-cancel" type="button">×</button>';
      prev.querySelector('.fz-reply-cancel').onclick = hideReplyPreview;
      input.parentElement.insertBefore(prev, input);
    }

    // Перехватываем отправку формы при активном ответе
    if (replyTargetId && input && input.value.trim()) {
      const form = input.closest('form') || input.parentElement;
      if (form && !form.dataset.fzReplyHooked) {
        form.dataset.fzReplyHooked = '1';
        const sendBtn = form.querySelector('button[type="submit"], button');
        if (sendBtn) {
          sendBtn.addEventListener('click', async (e) => {
            if (!replyTargetId) return;
            e.preventDefault();
            e.stopImmediatePropagation();
            const t = token();
            const txt = input.value.trim();
            if (!t || !txt) return;
            await fetch(`/api/messages/${replyTargetId}/reply`, {
              method: 'POST',
              headers: {'Content-Type': 'application/json', 'Authorization': 'Bearer ' + t},
              body: JSON.stringify({content: txt})
            });
            input.value = '';
            hideReplyPreview();
          }, true);
        }
      }
    }
  });

  obs.observe(document.body, {childList: true, subtree: true});
})();
