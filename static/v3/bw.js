/* Bluewave Academy v3 — shared front-end helpers (no dependencies). */
(function () {
  'use strict';
  var BW = window.BW = window.BW || {};

  /* ---------- CSRF + fetch ---------- */
  BW.csrf = function () {
    var m = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
    if (m) return decodeURIComponent(m[1]);
    var el = document.querySelector('input[name=csrfmiddlewaretoken]');
    return el ? el.value : '';
  };
  BW.post = function (url, data, opts) {
    opts = opts || {};
    var body, headers = { 'X-CSRFToken': BW.csrf(), 'X-Requested-With': 'XMLHttpRequest' };
    if (data instanceof FormData) { body = data; }
    else if (opts.json) { body = JSON.stringify(data || {}); headers['Content-Type'] = 'application/json'; }
    else { body = new FormData(); Object.keys(data || {}).forEach(function (k) { body.append(k, data[k]); }); }
    return fetch(url, { method: 'POST', body: body, headers: headers, credentials: 'same-origin', keepalive: !!opts.keepalive })
      .then(function (r) {
        return r.json().catch(function () { return {}; }).then(function (j) { j._status = r.status; return j; });
      });
  };
  BW.get = function (url) {
    return fetch(url, { credentials: 'same-origin', headers: { 'X-Requested-With': 'XMLHttpRequest' } })
      .then(function (r) { return r.json(); });
  };

  /* ---------- Escaping + tiny safe markdown ---------- */
  BW.esc = function (s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  };
  function inline(s) {
    return BW.esc(s)
      .replace(/`([^`\n]+)`/g, '<code>$1</code>')
      .replace(/\*\*([^*\n]+)\*\*/g, '<strong>$1</strong>')
      .replace(/(^|[\s(])\*([^*\n]+)\*/g, '$1<em>$2</em>')
      .replace(/(https?:\/\/[^\s<]+[^\s<.,;:!?)])/g, '<a href="$1" target="_blank" rel="noopener nofollow">$1</a>');
  }
  BW.md = function (text) {
    var src = String(text || '').replace(/\r\n/g, '\n');
    var blocks = [];
    src = src.replace(/```([\w+#.-]*)[^\n]*\n?([\s\S]*?)```/g, function (_, lang, code) {
      blocks.push('<pre class="bw-code" data-lang="' + BW.esc(lang || '') + '"><code>' + BW.esc(code.replace(/\n$/, '')) + '</code></pre>');
      return '\n\n\u0000' + (blocks.length - 1) + '\u0000\n\n';
    });
    return src.split(/\n{2,}/).map(function (chunk) {
      var c = chunk.trim();
      if (!c) return '';
      var ph = c.match(/^\u0000(\d+)\u0000$/);
      if (ph) return blocks[+ph[1]];
      var lines = c.split('\n');
      if (lines.every(function (l) { return /^\s*([-*]|\d+[.)])\s+/.test(l); })) {
        var ordered = /^\s*\d/.test(lines[0]);
        return (ordered ? '<ol>' : '<ul>') + lines.map(function (l) {
          return '<li>' + inline(l.replace(/^\s*([-*]|\d+[.)])\s+/, '')) + '</li>';
        }).join('') + (ordered ? '</ol>' : '</ul>');
      }
      var h = c.match(/^(#{1,4})\s+(.*)$/);
      if (h && lines.length === 1) return '<h4>' + inline(h[2]) + '</h4>';
      return '<p>' + lines.map(inline).join('<br>') + '</p>';
    }).join('');
  };
  BW.renderMarkdown = function (root) {
    (root || document).querySelectorAll('[data-md]').forEach(function (el) {
      if (el.dataset.mdDone) return;
      el.innerHTML = BW.md(el.textContent);
      el.dataset.mdDone = '1';
    });
  };

  /* ---------- Toasts ---------- */
  var icons = { success: 'fa-circle-check', error: 'fa-circle-xmark', danger: 'fa-circle-xmark', warning: 'fa-triangle-exclamation', info: 'fa-circle-info' };
  BW.toast = function (text, tag, ms) {
    tag = tag || 'info';
    var wrap = document.getElementById('bw-toasts');
    if (!wrap) { wrap = document.createElement('div'); wrap.id = 'bw-toasts'; document.body.appendChild(wrap); }
    var t = document.createElement('div');
    t.className = 'bw-toast ' + tag;
    t.setAttribute('role', 'status');
    t.innerHTML = '<i class="fa-solid ' + (icons[tag] || icons.info) + '"></i><span>' + BW.esc(text) + '</span><button aria-label="Dismiss">&times;</button>';
    t.querySelector('button').onclick = function () { t.remove(); };
    wrap.appendChild(t);
    setTimeout(function () { t.style.transition = 'opacity .3s'; t.style.opacity = '0'; setTimeout(function () { t.remove(); }, 320); }, ms || 5000);
  };
  function flushDjangoMessages() {
    var node = document.getElementById('bw-messages');
    if (!node) return;
    try { JSON.parse(node.textContent).forEach(function (m) { BW.toast(m.text, m.tag); }); } catch (e) { /* ignore */ }
  }

  /* ---------- Theme ---------- */
  BW.setTheme = function (t) {
    document.documentElement.setAttribute('data-theme', t);
    try { localStorage.setItem('bw-theme', t); } catch (e) { /* storage unavailable */ }
    document.querySelectorAll('[data-theme-icon]').forEach(function (i) { i.className = 'fa-solid ' + (t === 'dark' ? 'fa-sun' : 'fa-moon'); });
  };
  BW.toggleTheme = function () {
    BW.setTheme(document.documentElement.getAttribute('data-theme') === 'dark' ? 'light' : 'dark');
  };

  /* ---------- Shell interactions ---------- */
  function initShell() {
    var side = document.querySelector('.bw-sidebar');
    var overlay = document.querySelector('.bw-overlay');
    function close() { if (side) side.classList.remove('open'); if (overlay) overlay.classList.remove('show'); document.body.style.overflow = ''; }
    document.querySelectorAll('[data-bw-burger]').forEach(function (b) {
      b.addEventListener('click', function () {
        if (!side) return;
        var open = !side.classList.contains('open');
        side.classList.toggle('open', open); overlay && overlay.classList.toggle('show', open);
        document.body.style.overflow = open ? 'hidden' : '';
      });
    });
    overlay && overlay.addEventListener('click', close);
    document.addEventListener('keydown', function (e) { if (e.key === 'Escape') { close(); closeDropdowns(); } });

    document.querySelectorAll('[data-bw-dd]').forEach(function (dd) {
      var trigger = dd.querySelector('[data-bw-dd-trigger]');
      trigger && trigger.addEventListener('click', function (e) {
        e.stopPropagation();
        var open = !dd.classList.contains('open');
        closeDropdowns();
        dd.classList.toggle('open', open);
        if (open && dd.dataset.bwDd === 'notifications') loadNotifications();
      });
    });
    document.addEventListener('click', function (e) { if (!e.target.closest('[data-bw-dd]')) closeDropdowns(); });

    var pnav = document.querySelector('.bw-pnav');
    document.querySelectorAll('[data-bw-pnav-toggle]').forEach(function (b) {
      b.addEventListener('click', function () { pnav && pnav.classList.toggle('open'); });
    });
    document.querySelectorAll('[data-theme-toggle]').forEach(function (b) { b.addEventListener('click', BW.toggleTheme); });
    BW.setTheme(document.documentElement.getAttribute('data-theme') || 'light');
  }
  function closeDropdowns() { document.querySelectorAll('[data-bw-dd].open').forEach(function (d) { d.classList.remove('open'); }); }

  /* ---------- Notifications ---------- */
  var notifUrl = null;
  function timeAgo(iso) {
    var s = (Date.now() - new Date(iso).getTime()) / 1000;
    if (s < 60) return 'just now'; if (s < 3600) return Math.floor(s / 60) + 'm ago';
    if (s < 86400) return Math.floor(s / 3600) + 'h ago'; return Math.floor(s / 86400) + 'd ago';
  }
  function loadNotifications() {
    var list = document.getElementById('bwNotifList');
    if (!notifUrl || !list) return;
    BW.get(notifUrl).then(function (d) {
      var items = (d.notifications || []).slice(0, 15);
      var unread = items.filter(function (n) { return !n.is_read; }).length;
      setCount(unread);
      list.innerHTML = items.length ? items.map(function (n) {
        return '<a class="bw-notif' + (n.is_read ? '' : ' unread') + '" href="' + BW.esc(n.url || '#') + '"><strong>' + BW.esc(n.title) + '</strong><span>' + BW.esc(n.message) + ' · ' + timeAgo(n.created_at) + '</span></a>';
      }).join('') : '<div class="bw-empty" style="padding:1.5rem;"><i class="fa-regular fa-bell"></i>You\'re all caught up.</div>';
    }).catch(function () { /* offline */ });
  }
  function setCount(n) {
    var c = document.getElementById('bwNotifCount');
    if (!c) return;
    c.textContent = n > 9 ? '9+' : n;
    c.style.display = n ? '' : 'none';
  }
  BW.markAllRead = function (url) { BW.post(url, {}).then(function () { setCount(0); loadNotifications(); }); };
  function initNotifications() {
    var bell = document.querySelector('[data-bw-dd="notifications"]');
    if (!bell) return;
    notifUrl = bell.dataset.url;
    BW.get(notifUrl).then(function (d) { setCount((d.notifications || []).filter(function (n) { return !n.is_read; }).length); }).catch(function () {});
    try {
      var ws = new WebSocket((location.protocol === 'https:' ? 'wss://' : 'ws://') + location.host + '/ws/notifications/');
      ws.onmessage = function (ev) {
        var d = JSON.parse(ev.data);
        if (d.type === 'notification') { BW.toast(d.title + ': ' + d.message, 'info', 7000); loadNotifications(); }
      };
    } catch (e) { /* websockets unavailable */ }
  }

  document.addEventListener('DOMContentLoaded', function () {
    initShell();
    flushDjangoMessages();
    initNotifications();
    BW.renderMarkdown();
  });
})();
