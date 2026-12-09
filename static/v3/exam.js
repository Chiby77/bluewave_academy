/* Bluewave exam room runtime: autosave, server-synced timer, navigator,
   proctoring, code runner (Monaco), practice feedback and submission. */
(function () {
  'use strict';
  var cfg = JSON.parse(document.getElementById('exam-config').textContent);
  var form = document.getElementById('examForm');
  var questions = Array.prototype.slice.call(document.querySelectorAll('.ex-q'));
  var navDots = Array.prototype.slice.call(document.querySelectorAll('#navGrid .ex-dot'));
  var flagged = new Set((cfg.flagged || []).map(String));
  var dirty = {};
  var submitting = false;
  var current = 0;
  var LS_KEY = 'bw-exam-' + cfg.attemptId;

  /* ---------------- answers ---------------- */
  function valueOf(section) {
    var qid = section.dataset.qid, type = section.dataset.type;
    if (type === 'multi_select') {
      return Array.prototype.map.call(section.querySelectorAll('input[type=checkbox]:checked'), function (i) { return i.value; }).sort().join(',');
    }
    if (type === 'mcq' || type === 'true_false') {
      var c = section.querySelector('input[type=radio]:checked');
      return c ? c.value : '';
    }
    if (type === 'fill_blank') {
      var parts = Array.prototype.map.call(section.querySelectorAll('.ex-blank'), function (i) { return i.value.trim(); });
      var joined = parts.length > 1 ? (parts.some(Boolean) ? parts.join(' || ') : '') : (parts[0] || '');
      section.querySelector('[data-blank-target]').value = joined;
      return joined;
    }
    var field = section.querySelector('[name="question_' + qid + '"]');
    return field ? field.value : '';
  }
  function allAnswers() {
    var out = {};
    questions.forEach(function (s) { out[s.dataset.qid] = valueOf(s); });
    return out;
  }
  function isAnswered(section) { return valueOf(section).trim() !== ''; }

  function refreshNav() {
    var answered = 0;
    questions.forEach(function (s, i) {
      var a = isAnswered(s);
      if (a) answered++;
      var dot = navDots[i];
      if (!dot) return;
      dot.classList.toggle('answered', a);
      dot.classList.toggle('flagged', flagged.has(s.dataset.qid));
      dot.classList.toggle('current', i === current);
    });
    document.getElementById('answeredCount').textContent = answered;
    document.getElementById('progressBar').style.width = (questions.length ? answered / questions.length * 100 : 0) + '%';
    document.querySelectorAll('[data-flag]').forEach(function (b) { b.classList.toggle('on', flagged.has(b.dataset.flag)); });
    return answered;
  }

  /* ---------------- local backup ---------------- */
  function backupLocal() {
    try { localStorage.setItem(LS_KEY, JSON.stringify({ t: Date.now(), a: allAnswers() })); } catch (e) { /* ignore */ }
  }
  function restoreLocal() {
    var saved;
    try { saved = JSON.parse(localStorage.getItem(LS_KEY) || 'null'); } catch (e) { saved = null; }
    if (!saved || !saved.a) return;
    var restored = 0;
    questions.forEach(function (s) {
      var v = saved.a[s.dataset.qid];
      if (!v || isAnswered(s)) return;
      applyValue(s, v);
      dirty[s.dataset.qid] = true;
      restored++;
    });
    if (restored) { BW.toast('Restored ' + restored + ' unsaved answer(s) from this device.', 'info'); scheduleSave(200); }
  }
  function applyValue(s, v) {
    var type = s.dataset.type;
    if (type === 'mcq' || type === 'true_false') {
      var r = s.querySelector('input[value="' + CSS.escape(String(v).toLowerCase()) + '"]') || s.querySelector('input[value="' + CSS.escape(v) + '"]');
      if (r) r.checked = true;
    } else if (type === 'multi_select') {
      String(v).split(',').forEach(function (L) { var c = s.querySelector('input[value="' + CSS.escape(L.trim()) + '"]'); if (c) c.checked = true; });
    } else if (type === 'fill_blank') {
      var parts = String(v).split('||');
      s.querySelectorAll('.ex-blank').forEach(function (i, idx) { i.value = (parts[idx] || '').trim(); });
    } else {
      var f = s.querySelector('[name="question_' + s.dataset.qid + '"]');
      if (f) { f.value = v; if (s._editor) s._editor.setValue(v); }
    }
  }

  /* ---------------- autosave ---------------- */
  var saveTimer = null, saving = false, lastSaveOk = Date.now();
  var saveEl = document.getElementById('saveState');
  function setSave(state, text) {
    saveEl.className = 'ex-save ' + (state || '');
    saveEl.querySelector('span').textContent = text;
    saveEl.querySelector('i').className = 'fa-solid ' + (state === 'saving' ? 'fa-rotate fa-spin' : state === 'error' ? 'fa-triangle-exclamation' : 'fa-cloud');
  }
  function scheduleSave(delay) {
    clearTimeout(saveTimer);
    saveTimer = setTimeout(save, delay == null ? 1200 : delay);
  }
  function save(opts) {
    opts = opts || {};
    var ids = Object.keys(dirty);
    if ((!ids.length && !opts.flags) || saving || submitting) return Promise.resolve();
    var payload = { attempt_id: cfg.attemptId, answers: {}, flagged: Array.from(flagged).map(Number) };
    ids.forEach(function (id) {
      var s = questions.find(function (x) { return x.dataset.qid === id; });
      if (s) payload.answers[id] = valueOf(s);
    });
    dirty = {};
    saving = true;
    setSave('saving', 'Saving…');
    return BW.post(cfg.autosaveUrl, payload, { json: true, keepalive: !!opts.keepalive }).then(function (d) {
      saving = false;
      if (d.expired && d.redirect_url) { return expired(d.redirect_url); }
      if (d._status >= 400 || !d.saved) throw new Error(d.error || 'save failed');
      lastSaveOk = Date.now();
      setSave('', 'Saved');
      if (typeof d.seconds_remaining === 'number') syncTimer(d.seconds_remaining);
    }).catch(function () {
      saving = false;
      ids.forEach(function (id) { dirty[id] = true; });
      setSave('error', 'Offline — retrying');
      scheduleSave(5000);
    });
  }
  function markDirty(section) {
    dirty[section.dataset.qid] = true;
    refreshNav();
    backupLocal();
    setSave('saving', 'Unsaved');
    scheduleSave();
  }
  form.addEventListener('input', function (e) {
    var s = e.target.closest('.ex-q');
    if (!s) return;
    if (e.target.classList.contains('ex-essay')) wordCount(s);
    markDirty(s);
  });
  form.addEventListener('change', function (e) { var s = e.target.closest('.ex-q'); if (s) markDirty(s); });
  setInterval(function () { if (Object.keys(dirty).length) save(); }, 20000);

  function wordCount(s) {
    var t = s.querySelector('.ex-essay'), out = s.querySelector('[data-wordcount]');
    if (t && out) out.textContent = (t.value.trim().match(/\S+/g) || []).length;
  }
  questions.forEach(function (s) {
    wordCount(s);
    if (s.dataset.type === 'fill_blank') {
      var v = s.querySelector('[data-blank-target]').value;
      if (v) applyValue(s, v);
    }
  });

  /* ---------------- flags ---------------- */
  document.querySelectorAll('[data-flag]').forEach(function (b) {
    b.addEventListener('click', function () {
      var id = b.dataset.flag;
      flagged.has(id) ? flagged.delete(id) : flagged.add(id);
      refreshNav();
      save({ flags: true });
    });
  });

  /* ---------------- navigation ---------------- */
  var onePerPage = !!cfg.onePerPage;
  if (onePerPage) form.classList.add('ex-one');
  function go(i, scroll) {
    if (i < 0 || i >= questions.length) return;
    if (onePerPage && !cfg.allowBack && i < current) { BW.toast('Going back is disabled for this exam.', 'warning'); return; }
    current = i;
    if (onePerPage) {
      questions.forEach(function (s, idx) { s.classList.toggle('active', idx === i); });
      window.scrollTo({ top: 0, behavior: 'smooth' });
    } else if (scroll !== false) {
      questions[i].scrollIntoView({ behavior: 'smooth', block: 'start' });
    }
    var s = questions[i];
    if (s._editor) setTimeout(function () { s._editor.layout(); }, 50);
    refreshNav();
    closeNav();
  }
  navDots.forEach(function (d) { d.addEventListener('click', function () { go(+d.dataset.go); }); });
  document.querySelectorAll('[data-next]').forEach(function (b) { b.addEventListener('click', function () { go(+b.closest('.ex-q').dataset.index + 1); }); });
  document.querySelectorAll('[data-prev]').forEach(function (b) {
    if (onePerPage && !cfg.allowBack) b.style.visibility = 'hidden';
    b.addEventListener('click', function () { go(+b.closest('.ex-q').dataset.index - 1); });
  });
  document.querySelectorAll('[data-finish]').forEach(function (b) { b.addEventListener('click', openSubmit); });
  document.querySelectorAll('[data-clear]').forEach(function (b) {
    b.addEventListener('click', function () {
      var s = b.closest('.ex-q');
      s.querySelectorAll('input[type=radio],input[type=checkbox]').forEach(function (i) { i.checked = false; });
      s.querySelectorAll('input[type=text],textarea:not(.ex-code-src)').forEach(function (i) { i.value = ''; });
      markDirty(s);
    });
  });
  if (!onePerPage && 'IntersectionObserver' in window) {
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) { if (en.isIntersecting) { current = +en.target.dataset.index; refreshNav(); } });
    }, { rootMargin: '-40% 0px -55% 0px' });
    questions.forEach(function (s) { io.observe(s); });
  }
  var nav = document.getElementById('exNav'), navOverlay = document.getElementById('navOverlay');
  function closeNav() { nav.classList.remove('open'); navOverlay.classList.remove('show'); }
  document.getElementById('navToggle').addEventListener('click', function () { nav.classList.toggle('open'); navOverlay.classList.toggle('show'); });
  navOverlay.addEventListener('click', closeNav);
  document.addEventListener('keydown', function (e) {
    if (e.target.closest('textarea, input[type=text], .monaco-editor')) return;
    if (e.key === 'ArrowRight' && onePerPage) go(current + 1);
    if (e.key === 'ArrowLeft' && onePerPage) go(current - 1);
  });

  /* ---------------- timer ---------------- */
  var remaining = typeof cfg.secondsRemaining === 'number' ? cfg.secondsRemaining : null;
  var endAt = remaining == null ? null : Date.now() + remaining * 1000;
  var warned5 = false, warned1 = false;
  function syncTimer(sec) { if (endAt != null) endAt = Date.now() + sec * 1000; }
  function tick() {
    if (endAt == null) return;
    var left = Math.max(0, Math.round((endAt - Date.now()) / 1000));
    var h = Math.floor(left / 3600), m = Math.floor(left % 3600 / 60), s = left % 60;
    document.getElementById('timerText').textContent = (h ? h + ':' + String(m).padStart(2, '0') : m) + ':' + String(s).padStart(2, '0');
    var t = document.getElementById('timer');
    t.classList.toggle('warn', left <= 300 && left > 60);
    t.classList.toggle('danger', left <= 60);
    if (left <= 300 && !warned5) { warned5 = true; BW.toast('5 minutes left — check your flagged questions.', 'warning', 8000); }
    if (left <= 60 && !warned1) { warned1 = true; BW.toast('1 minute left. Your paper will submit automatically.', 'danger', 8000); }
    if (left === 0) doSubmit(true);
  }
  if (endAt != null) { tick(); setInterval(tick, 1000); }

  /* ---------------- proctoring ---------------- */
  var lastEvent = 0;
  function proctor(kind, detail) {
    if (!cfg.trackTabs || submitting) return;
    var now = Date.now();
    if (kind !== 'fullscreen_exit' && now - lastEvent < 1500) return; // blur+hidden fire together
    lastEvent = now;
    BW.post(cfg.proctorUrl, { kind: kind, detail: detail || '' }, { keepalive: true }).then(function (d) {
      if (!d || d._status >= 400) return;
      if (d.force_submit) { BW.toast('Tab-switch limit reached — submitting your paper.', 'danger'); doSubmit(true); return; }
      if (kind !== 'paste') {
        var msg = 'Leaving the exam was recorded (' + d.tab_switches + (cfg.maxTabSwitches ? ' of ' + cfg.maxTabSwitches : '') + ').';
        BW.toast(msg, 'warning', 6000);
      }
    });
  }
  document.addEventListener('visibilitychange', function () { if (document.hidden) { save({ keepalive: true }); proctor('hidden'); } });
  window.addEventListener('blur', function () { setTimeout(function () { if (!document.hidden && !document.hasFocus()) proctor('blur'); }, 300); });
  form.addEventListener('paste', function (e) {
    var len = ((e.clipboardData && e.clipboardData.getData('text')) || '').length;
    if (len > 40) proctor('paste', len + ' chars');
  });

  /* ---------------- fullscreen ---------------- */
  var gate = document.getElementById('fsGate');
  function inFs() { return !!(document.fullscreenElement || document.webkitFullscreenElement); }
  function requestFs() {
    var el = document.documentElement;
    var fn = el.requestFullscreen || el.webkitRequestFullscreen;
    if (fn) fn.call(el).catch(function () {});
  }
  if (cfg.requireFullscreen && (document.fullscreenEnabled || document.webkitFullscreenEnabled)) {
    if (!inFs()) gate.hidden = false;
    document.getElementById('enterFs').addEventListener('click', function () { requestFs(); });
    document.addEventListener('fullscreenchange', function () {
      gate.hidden = inFs() || submitting;
      if (!inFs() && !submitting) proctor('fullscreen_exit');
    });
  }

  /* ---------------- code questions ---------------- */
  var codeBlocks = Array.prototype.slice.call(document.querySelectorAll('.ex-code'));
  var monacoMap = { python: 'python', javascript: 'javascript', typescript: 'typescript', java: 'java', c: 'c', cpp: 'cpp',
    csharp: 'csharp', vbnet: 'vb', vb: 'vb', go: 'go', rust: 'rust', kotlin: 'kotlin', php: 'php', ruby: 'ruby', sql: 'sql',
    bash: 'shell', html: 'html', css: 'css', swift: 'swift', r: 'r', dart: 'dart', scala: 'scala', perl: 'perl', lua: 'lua' };
  if (codeBlocks.length) {
    var s = document.createElement('script');
    s.src = 'https://cdn.jsdelivr.net/npm/monaco-editor@0.52.0/min/vs/loader.js';
    s.onload = function () {
      window.MonacoEnvironment = { getWorkerUrl: function () { return 'data:text/javascript;charset=utf-8,' + encodeURIComponent("self.MonacoEnvironment={baseUrl:'https://cdn.jsdelivr.net/npm/monaco-editor@0.52.0/min/'};importScripts('https://cdn.jsdelivr.net/npm/monaco-editor@0.52.0/min/vs/base/worker/workerMain.js');"); } };
      window.require.config({ paths: { vs: 'https://cdn.jsdelivr.net/npm/monaco-editor@0.52.0/min/vs' } });
      window.require(['vs/editor/editor.main'], function () {
        var dark = document.documentElement.getAttribute('data-theme') === 'dark';
        codeBlocks.forEach(function (block) {
          var src = block.querySelector('.ex-code-src');
          var section = block.closest('.ex-q');
          var ed = monaco.editor.create(block.querySelector('[data-editor]'), {
            value: src.value, language: monacoMap[block.dataset.language] || 'plaintext', theme: 'vs-dark',
            automaticLayout: true, minimap: { enabled: false }, fontSize: 14, tabSize: 4, scrollBeyondLastLine: false,
            fontFamily: 'JetBrains Mono, Menlo, Consolas, monospace', wordWrap: 'on'
          });
          ed.onDidChangeModelContent(function () { src.value = ed.getValue(); markDirty(section); });
          section._editor = ed;
          block.classList.add('monaco');
        });
        void dark;
      });
    };
    document.head.appendChild(s);
  }
  // Tab key inserts spaces in the plain textarea fallback
  document.querySelectorAll('.ex-code-src').forEach(function (ta) {
    ta.addEventListener('keydown', function (e) {
      if (e.key !== 'Tab') return;
      e.preventDefault();
      var st = ta.selectionStart;
      ta.value = ta.value.slice(0, st) + '    ' + ta.value.slice(ta.selectionEnd);
      ta.selectionStart = ta.selectionEnd = st + 4;
      markDirty(ta.closest('.ex-q'));
    });
  });
  document.querySelectorAll('[data-run]').forEach(function (btn) {
    btn.addEventListener('click', function () {
      var block = btn.closest('.ex-code'), section = btn.closest('.ex-q'), out = block.querySelector('[data-output]');
      var stdin = block.querySelector('.ex-stdin');
      if (btn.dataset.run === 'custom' && stdin.hidden) { stdin.hidden = false; stdin.focus(); BW.toast('Type input, then press ▶ again.', 'info', 3000); return; }
      out.hidden = false;
      out.innerHTML = '<span class="dim">Running…</span>';
      btn.disabled = true;
      BW.post(cfg.runUrl, { question_id: section.dataset.qid, code: block.querySelector('.ex-code-src').value,
        mode: btn.dataset.run, stdin: stdin.value }).then(function (d) {
        btn.disabled = false;
        if (d.error && !d.results && !d.result) { out.innerHTML = '<span class="fail">' + BW.esc(d.error) + '</span>'; return; }
        if (d.unavailable) { out.innerHTML = '<span class="dim">' + BW.esc(d.error || 'Code execution is unavailable right now — your code is still saved and will be marked.') + '</span>'; return; }
        if (d.mode === 'tests') {
          var pass = d.results.filter(function (r) { return r.passed; }).length;
          out.innerHTML = '<div class="' + (pass === d.results.length ? 'pass' : 'fail') + '">' + pass + '/' + d.results.length + ' example tests passed</div>' +
            d.results.map(function (r, i) {
              return '\n<span class="' + (r.passed ? 'pass' : 'fail') + '">' + (r.passed ? '✔' : '✘') + ' Test ' + (i + 1) + '</span>' +
                (r.passed ? '' : '\n<span class="dim">expected:</span> ' + BW.esc(r.expected) + '\n<span class="dim">got:</span>      ' + BW.esc(r.actual || '(no output)') + (r.stderr ? '\n<span class="fail">' + BW.esc(r.stderr) + '</span>' : ''));
            }).join('');
        } else {
          var r = d.result || {};
          if (r.error) { out.innerHTML = '<span class="fail">' + BW.esc(r.error) + '</span>'; return; }
          out.innerHTML = BW.esc(r.stdout || '') + (r.compile_output ? '<span class="fail">' + BW.esc(r.compile_output) + '</span>' : '') +
            (r.stderr ? '<span class="fail">' + BW.esc(r.stderr) + '</span>' : '') + '\n<span class="dim">— ' + BW.esc(r.status || 'done') + '</span>';
        }
      }).catch(function () { btn.disabled = false; out.innerHTML = '<span class="fail">Network error.</span>'; });
    });
  });

  /* ---------------- practice feedback ---------------- */
  document.querySelectorAll('[data-check]').forEach(function (btn) {
    btn.addEventListener('click', function () {
      var section = btn.closest('.ex-q'), box = section.querySelector('.ex-feedback');
      BW.post(cfg.checkUrl, { question_id: btn.dataset.check, answer: valueOf(section) }).then(function (d) {
        box.hidden = false;
        if (d.objective) {
          box.className = 'ex-feedback ' + (d.correct ? 'ok' : 'bad');
          box.innerHTML = (d.correct ? '<b>Correct!</b> ' : '<b>Not quite.</b> Answer: <code>' + BW.esc(d.answer) + '</code> ') + (d.explanation ? '<div class="bw-mt-1">' + BW.md(d.explanation) + '</div>' : '');
        } else {
          box.className = 'ex-feedback info';
          box.innerHTML = '<b>Model answer:</b>' + BW.md(d.model_answer || '') + (d.explanation ? BW.md(d.explanation) : '');
        }
      });
    });
  });

  /* ---------------- submission ---------------- */
  var modal = document.getElementById('submitModal');
  function openSubmit() {
    var answered = refreshNav();
    document.getElementById('sumAnswered').textContent = answered;
    document.getElementById('sumBlank').textContent = questions.length - answered;
    document.getElementById('sumFlagged').textContent = flagged.size;
    document.getElementById('sumWarn').textContent = questions.length - answered
      ? 'You still have unanswered questions. You cannot change your answers after submitting.'
      : 'All questions answered. You cannot change your answers after submitting.';
    modal.hidden = false;
  }
  document.getElementById('openSubmit').addEventListener('click', openSubmit);
  document.getElementById('cancelSubmit').addEventListener('click', function () { modal.hidden = true; });
  document.getElementById('confirmSubmit').addEventListener('click', function () { doSubmit(false); });

  function expired(url) {
    submitting = true;
    try { localStorage.removeItem(LS_KEY); } catch (e) { /* ignore */ }
    BW.toast('Time is up — your paper was submitted.', 'warning');
    setTimeout(function () { window.location.href = url; }, 900);
  }
  function doSubmit(auto) {
    if (submitting) return;
    submitting = true;
    modal.hidden = true;
    document.getElementById('submitting').hidden = false;
    var fd = new FormData();
    questions.forEach(function (s) {
      var qid = s.dataset.qid, v = valueOf(s);
      if (s.dataset.type === 'multi_select' && v) v.split(',').forEach(function (L) { fd.append('question_' + qid, L); });
      else fd.append('question_' + qid, v);
    });
    if (auto) fd.append('auto', '1');
    var attempt = 0;
    (function send() {
      BW.post(cfg.submitUrl, fd).then(function (d) {
        if (d.redirect_url) {
          try { localStorage.removeItem(LS_KEY); } catch (e) { /* ignore */ }
          window.location.href = d.redirect_url;
        } else { throw new Error(d.error || 'submit failed'); }
      }).catch(function () {
        attempt++;
        if (attempt < 6) { setTimeout(send, 1500 * attempt); return; }
        submitting = false;
        document.getElementById('submitting').hidden = true;
        BW.toast('Could not reach the server. Your answers are saved on this device — check your connection and press Submit again.', 'danger', 10000);
      });
    })();
  }
  window.addEventListener('beforeunload', function (e) {
    if (submitting) return;
    if (Object.keys(dirty).length) save({ keepalive: true });
    e.preventDefault();
    e.returnValue = '';
  });

  /* ---------------- init ---------------- */
  restoreLocal();
  if (onePerPage) go(0, false);
  refreshNav();
  if (!questions.length) document.getElementById('openSubmit').disabled = true;
})();
