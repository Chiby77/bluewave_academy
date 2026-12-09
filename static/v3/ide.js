/* Bluewave Code IDE — Monaco editor, in-browser runtimes (JS worker, Pyodide,
   sql.js, HTML preview) and server sandbox for compiled languages. */
(function () {
  'use strict';
  var cfg = JSON.parse(document.getElementById('ide-config').textContent);
  var $ = function (id) { return document.getElementById(id); };
  var langs = {};
  cfg.languages.forEach(function (l) { langs[l.key] = l; });
  var editor = null, monacoReady = false;
  var current = cfg.snippet ? { id: cfg.snippet.id, share_id: cfg.snippet.share_id, is_public: cfg.snippet.is_public } : { id: null };
  var lang = (cfg.snippet && cfg.snippet.language) || cfg.initialLanguage || safeGet('bw-ide-lang') || 'python';
  if (!langs[lang]) lang = 'python';
  var running = false, worker = null, killTimer = null;
  var drafts = {};
  try { drafts = JSON.parse(localStorage.getItem('bw-ide-drafts') || '{}'); } catch (e) { drafts = {}; }

  function safeGet(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
  function safeSet(k, v) { try { localStorage.setItem(k, v); } catch (e) { /* ignore */ } }

  /* ---------------- language picker ---------------- */
  var sel = $('langSelect');
  var groups = { browser: [], server: [] };
  cfg.languages.forEach(function (l) { (l.browser ? groups.browser : groups.server).push(l); });
  [['Runs in your browser', groups.browser], [cfg.serverRunner ? 'Runs on Bluewave servers' : 'Server languages (sandbox not connected)', groups.server]].forEach(function (g) {
    var og = document.createElement('optgroup'); og.label = g[0];
    g[1].forEach(function (l) { var o = document.createElement('option'); o.value = l.key; o.textContent = l.label; og.appendChild(o); });
    sel.appendChild(og);
  });
  sel.value = lang;

  function initialCode() {
    if (cfg.snippet && cfg.snippet.language === lang) return cfg.snippet.code;
    return drafts[lang] || langs[lang].starter || '';
  }
  function getCode() { return editor ? editor.getValue() : $('fallbackEditor').value; }
  function setCode(v) { if (editor) editor.setValue(v); else $('fallbackEditor').value = v; }

  function updateWhere() {
    var l = langs[lang];
    var where = l.browser ? (cfg.serverRunner && ['python', 'javascript', 'sql'].indexOf(lang) !== -1 ? 'Browser · Shift+Run = server' : 'Runs in your browser')
      : (cfg.serverRunner ? 'Runs on server sandbox' : 'Server sandbox not connected');
    $('runWhere').textContent = where;
    $('previewTab').hidden = l.browser !== 'html';
    $('statusRight').textContent = l.label + ' · ' + l.filename;
  }

  sel.addEventListener('change', function () {
    drafts[lang] = getCode(); persistDrafts();
    lang = sel.value; safeSet('bw-ide-lang', lang);
    if (editor) monaco.editor.setModelLanguage(editor.getModel(), langs[lang].monaco);
    setCode(drafts[lang] || langs[lang].starter || '');
    current = { id: null };
    updateWhere();
    if (langs[lang].browser === 'html') tab('preview');
  });
  function persistDrafts() { safeSet('bw-ide-drafts', JSON.stringify(drafts)); }

  /* ---------------- editor ---------------- */
  $('fallbackEditor').value = initialCode();
  var loader = document.createElement('script');
  loader.src = 'https://cdn.jsdelivr.net/npm/monaco-editor@0.52.0/min/vs/loader.js';
  loader.onload = function () {
    window.MonacoEnvironment = { getWorkerUrl: function () { return 'data:text/javascript;charset=utf-8,' + encodeURIComponent("self.MonacoEnvironment={baseUrl:'https://cdn.jsdelivr.net/npm/monaco-editor@0.52.0/min/'};importScripts('https://cdn.jsdelivr.net/npm/monaco-editor@0.52.0/min/vs/base/worker/workerMain.js');"); } };
    window.require.config({ paths: { vs: 'https://cdn.jsdelivr.net/npm/monaco-editor@0.52.0/min/vs' } });
    window.require(['vs/editor/editor.main'], function () {
      var value = $('fallbackEditor').value;
      $('editor').innerHTML = '';
      editor = monaco.editor.create($('editor'), {
        value: value, language: langs[lang].monaco, automaticLayout: true, fontSize: 14, tabSize: 4,
        theme: document.documentElement.getAttribute('data-theme') === 'light' ? 'vs' : 'vs-dark',
        minimap: { enabled: window.innerWidth > 1100 }, fontFamily: 'JetBrains Mono, Menlo, Consolas, monospace',
        fontLigatures: true, scrollBeyondLastLine: false, smoothScrolling: true, bracketPairColorization: { enabled: true },
        padding: { top: 12 }
      });
      editor.addCommand(monaco.KeyMod.CtrlCmd | monaco.KeyCode.Enter, function () { run(false); });
      editor.addCommand(monaco.KeyMod.CtrlCmd | monaco.KeyCode.KeyS, save);
      editor.onDidChangeModelContent(function () { drafts[lang] = editor.getValue(); debounceDraft(); livePreview(); });
      editor.onDidChangeCursorPosition(function (e) { $('statusLeft').textContent = 'Ln ' + e.position.lineNumber + ', Col ' + e.position.column; });
      monacoReady = true;
    });
  };
  document.head.appendChild(loader);
  $('fallbackEditor').addEventListener('keydown', function (e) {
    if (e.key === 'Tab') { e.preventDefault(); var t = e.target, s = t.selectionStart; t.value = t.value.slice(0, s) + '    ' + t.value.slice(t.selectionEnd); t.selectionStart = t.selectionEnd = s + 4; }
  });
  var draftTimer;
  function debounceDraft() { clearTimeout(draftTimer); draftTimer = setTimeout(persistDrafts, 800); }
  document.addEventListener('keydown', function (e) {
    if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') { e.preventDefault(); run(e.shiftKey); }
    if ((e.ctrlKey || e.metaKey) && (e.key === 's' || e.key === 'S')) { e.preventDefault(); save(); }
  });

  /* ---------------- panels ---------------- */
  function tab(name) {
    document.querySelectorAll('.ide-tabs [data-tab]').forEach(function (b) { b.classList.toggle('active', b.dataset.tab === name); });
    document.querySelectorAll('.ide-pane').forEach(function (p) { p.hidden = p.dataset.pane !== name; });
  }
  document.querySelectorAll('.ide-tabs [data-tab]').forEach(function (b) { b.addEventListener('click', function () { tab(b.dataset.tab); }); });
  var out = $('output');
  function clearOut() { out.innerHTML = ''; }
  function print(text, cls) {
    var span = document.createElement('span');
    if (cls) span.className = cls;
    span.textContent = text;
    out.appendChild(span);
    out.scrollTop = out.scrollHeight;
  }
  $('btnClear').onclick = clearOut;

  // resizable split
  (function () {
    var g = $('gutter'), side = $('sidePanel'), drag = false;
    g.addEventListener('mousedown', function () { drag = true; document.body.style.userSelect = 'none'; });
    window.addEventListener('mouseup', function () { drag = false; document.body.style.userSelect = ''; });
    window.addEventListener('mousemove', function (e) {
      if (!drag) return;
      var w = Math.max(260, Math.min(window.innerWidth - 300, window.innerWidth - e.clientX));
      side.style.width = w + 'px';
    });
  })();

  /* ---------------- run ---------------- */
  function setRunning(on) {
    running = on;
    $('btnRun').classList.toggle('running', on);
    $('btnRun').innerHTML = on ? '<i class="fa-solid fa-stop"></i><span class="bw-hide-sm"> Stop</span>' : '<i class="fa-solid fa-play"></i><span class="bw-hide-sm"> Run</span>';
  }
  function stop() {
    if (worker) { worker.terminate(); worker = null; pyWorker = null; }
    clearTimeout(killTimer);
    setRunning(false);
    print('\n⏹ Stopped.\n', 'warn');
  }
  $('btnRun').onclick = function (e) { running ? stop() : run(e.shiftKey); };

  function run(forceServer) {
    var l = langs[lang], code = getCode(), stdin = $('stdin').value;
    tab(l.browser === 'html' ? 'preview' : 'output');
    if (l.browser !== 'html') { clearOut(); print('▶ ' + l.label + '\n', 'dim'); }
    var t0 = performance.now();
    var done = function () { setRunning(false); $('statusLeft').textContent = 'Finished in ' + Math.round(performance.now() - t0) + ' ms'; };
    if (l.browser === 'html') { renderPreview(code); return; }
    if (!forceServer && l.browser === 'js') { setRunning(true); return runJs(code, stdin, done); }
    if (!forceServer && l.browser === 'pyodide') { setRunning(true); return runPython(code, stdin, done); }
    if (!forceServer && l.browser === 'sqljs') { setRunning(true); return runSql(code, done); }
    return runServer(code, stdin, done);
  }

  function runServer(code, stdin, done) {
    if (!cfg.serverRunner) { print('This language needs the server sandbox, which is not connected yet.\nJavaScript, Python, HTML/CSS and SQL run right here in your browser.\n', 'warn'); return; }
    if (!cfg.authenticated) { print('Sign in (free) to run this language on Bluewave servers.\n', 'warn'); print(cfg.loginUrl + '\n', 'dim'); return; }
    setRunning(true);
    fetch(cfg.runUrl, { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json', 'X-CSRFToken': BW.csrf() },
      body: JSON.stringify({ language: lang, code: code, stdin: stdin, snippet_id: current.id }) })
      .then(function (r) { return r.json(); })
      .then(function (r) {
        if (r.error && !('stdout' in r)) { print(r.error + '\n', 'err'); return; }
        if (r.compile_output) print(r.compile_output + '\n', 'err');
        if (r.stdout) print(r.stdout);
        if (r.stderr) print((r.stdout ? '\n' : '') + r.stderr, 'err');
        print('\n— ' + (r.status || (r.ok ? 'OK' : 'Error')) + (r.time ? ' · ' + r.time + 's' : '') + (r.exit_code != null ? ' · exit ' + r.exit_code : '') + '\n', r.ok ? 'ok' : 'dim');
        if (!r.ok && (r.stderr || r.compile_output)) offerFix(r.stderr || r.compile_output);
      })
      .catch(function () { print('Network error — could not reach the sandbox.\n', 'err'); })
      .then(done);
  }

  // JavaScript: run in a Web Worker so infinite loops can be stopped.
  function runJs(code, stdin, done) {
    var src = [
      'var __lines = ' + JSON.stringify(stdin.split('\n')) + ', __i = 0;',
      'function __fmt(a){ return a.map(function(x){ if (typeof x === "string") return x; try { return JSON.stringify(x, null, 2); } catch(e){ return String(x); } }).join(" "); }',
      'console.log = function(){ postMessage({t:"out", v: __fmt([].slice.call(arguments)) + "\\n"}); };',
      'console.error = function(){ postMessage({t:"err", v: __fmt([].slice.call(arguments)) + "\\n"}); };',
      'console.warn = function(){ postMessage({t:"warn", v: __fmt([].slice.call(arguments)) + "\\n"}); };',
      'console.info = console.log; console.table = function(x){ console.log(x); };',
      'function prompt(q){ if (q) postMessage({t:"out", v: q}); var v = __lines[__i++]; postMessage({t:"out", v: (v === undefined ? "" : v) + "\\n"}); return v === undefined ? null : v; }',
      'var readline = function(){ return __lines[__i++] || ""; };',
      'self.onmessage = async function(){ try { await (async function(){\n' + code + '\n})(); postMessage({t:"done"}); } catch(e){ postMessage({t:"err", v: (e && e.stack || String(e)) + "\\n"}); postMessage({t:"done", error: true}); } };'
    ].join('\n');
    var blob = new Blob([src], { type: 'application/javascript' });
    worker = new Worker(URL.createObjectURL(blob));
    worker.onmessage = function (e) {
      var m = e.data;
      if (m.t === 'out') print(m.v);
      else if (m.t === 'err') { print(m.v, 'err'); offerFix(m.v); }
      else if (m.t === 'warn') print(m.v, 'warn');
      else if (m.t === 'done') { finishWorker(); print('\n— done\n', 'dim'); done(); }
    };
    worker.onerror = function (e) { print(String(e.message) + '\n', 'err'); finishWorker(); done(); };
    worker.postMessage('go');
    killTimer = setTimeout(function () { if (running) { print('\n⏱ Stopped after 10 s (infinite loop?).\n', 'err'); finishWorker(); done(); } }, 10000);
  }
  function finishWorker() { clearTimeout(killTimer); if (worker) { worker.terminate(); worker = null; } }

  // Python via Pyodide (WebAssembly) in a reusable worker.
  var pyWorker = null, pyReady = null;
  function getPyWorker() {
    if (pyWorker) return pyReady;
    var src = [
      'importScripts("https://cdn.jsdelivr.net/pyodide/v0.26.4/full/pyodide.js");',
      'var py = null;',
      'async function boot(){ py = await loadPyodide({ stdout: function(s){ postMessage({t:"out", v:s + "\\n"}); }, stderr: function(s){ postMessage({t:"err", v:s + "\\n"}); } }); postMessage({t:"ready"}); }',
      'var booting = boot();',
      'self.onmessage = async function(e){ await booting; var d = e.data;',
      '  try {',
      '    py.globals.set("__stdin_text", d.stdin);',
      '    await py.runPythonAsync("import sys, io, builtins\\nsys.stdin = io.StringIO(__stdin_text)\\ndef __bw_input(p=\\"\\"):\\n    if p: print(p, end=\\"\\")\\n    line = sys.stdin.readline()\\n    if not line: raise EOFError(\\"No more input — add values in the Input tab\\")\\n    v = line.rstrip(\\"\\\\n\\")\\n    print(v)\\n    return v\\nbuiltins.input = __bw_input");',
      '    try { await py.loadPackagesFromImports(d.code); } catch (x) {}',
      '    await py.runPythonAsync(d.code); postMessage({t:"done"});',
      '  } catch(err) { postMessage({t:"err", v: String(err.message || err) }); postMessage({t:"done", error:true}); }',
      '};'
    ].join('\n');
    pyWorker = worker = new Worker(URL.createObjectURL(new Blob([src], { type: 'application/javascript' })));
    pyReady = new Promise(function (resolve) {
      pyWorker.addEventListener('message', function onReady(e) { if (e.data.t === 'ready') { pyWorker.removeEventListener('message', onReady); resolve(pyWorker); } });
    });
    return pyReady;
  }
  function runPython(code, stdin, done) {
    var first = !pyWorker;
    if (first) print('Loading Python (first run downloads ~10 MB, then it is cached)…\n', 'dim');
    getPyWorker().then(function (w) {
      worker = w;
      w.onmessage = function (e) {
        var m = e.data;
        if (m.t === 'out') print(m.v);
        else if (m.t === 'err') { print(m.v, 'err'); offerFix(m.v); }
        else if (m.t === 'done') { clearTimeout(killTimer); print('\n— done\n', 'dim'); done(); }
      };
      killTimer = setTimeout(function () {
        if (!running) return;
        print('\n⏱ Stopped after 20 s (infinite loop?). Python will reload on next run.\n', 'err');
        w.terminate(); pyWorker = null; worker = null; done();
      }, 20000);
      w.postMessage({ code: code, stdin: stdin });
    });
  }

  // SQL via sql.js (SQLite compiled to WebAssembly)
  var SQLp = null;
  function runSql(code, done) {
    if (!SQLp) {
      SQLp = new Promise(function (resolve, reject) {
        var s = document.createElement('script');
        s.src = 'https://cdnjs.cloudflare.com/ajax/libs/sql.js/1.10.2/sql-wasm.js';
        s.onload = function () { window.initSqlJs({ locateFile: function (f) { return 'https://cdnjs.cloudflare.com/ajax/libs/sql.js/1.10.2/' + f; } }).then(resolve, reject); };
        s.onerror = reject;
        document.head.appendChild(s);
      });
    }
    SQLp.then(function (SQL) {
      var db = new SQL.Database();
      try {
        var results = db.exec(code);
        if (!results.length) print('Statements executed — no rows returned.\n', 'ok');
        results.forEach(function (r) {
          var t = '<table><tr>' + r.columns.map(function (c) { return '<th>' + BW.esc(c) + '</th>'; }).join('') + '</tr>' +
            r.values.map(function (row) { return '<tr>' + row.map(function (v) { return '<td>' + BW.esc(v === null ? 'NULL' : v) + '</td>'; }).join('') + '</tr>'; }).join('') + '</table>';
          var div = document.createElement('div'); div.innerHTML = t; out.appendChild(div);
          print(r.values.length + ' row(s)\n', 'dim');
        });
      } catch (e) { print(String(e.message || e) + '\n', 'err'); offerFix(String(e.message || e)); }
      db.close();
      done();
    }).catch(function () { print('Could not load the SQL engine.\n', 'err'); done(); });
  }

  // HTML / CSS live preview
  var previewTimer;
  function renderPreview(code) {
    var html = lang === 'css' ? '<!DOCTYPE html><html><head><style>' + code + '</style></head><body><div class="card"><h1>CSS preview</h1><p>Style this page with your CSS.</p><button>Button</button></div></body></html>' : code;
    $('preview').srcdoc = html;
  }
  function livePreview() {
    if (langs[lang].browser !== 'html') return;
    clearTimeout(previewTimer);
    previewTimer = setTimeout(function () { renderPreview(getCode()); }, 600);
  }

  /* ---------------- AI ---------------- */
  var lastError = '';
  function offerFix(err) { lastError = String(err || '').slice(0, 3000); }
  function aiRequest(payload) {
    if (!cfg.authenticated) { tab('ai'); $('aiOut').innerHTML = '<p>Sign in (free) to use the AI assistant. <a href="' + cfg.loginUrl + '">Sign in →</a></p>'; return; }
    tab('ai');
    $('aiOut').innerHTML = '<p class="dim"><i class="fa-solid fa-spinner fa-spin"></i> Thinking…</p>';
    payload.code = getCode(); payload.language = langs[lang].label;
    if (lastError && payload.action === 'fix') payload.error = lastError;
    fetch(cfg.aiUrl, { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json', 'X-CSRFToken': BW.csrf() }, body: JSON.stringify(payload) })
      .then(function (r) { return r.json(); })
      .then(function (d) {
        if (!d.ok) { $('aiOut').innerHTML = '<p class="dim">' + BW.esc(d.error || 'AI unavailable') + '</p>'; return; }
        $('aiOut').innerHTML = BW.md(d.text) + '<p class="dim" style="font-size:.72rem;">via ' + BW.esc(d.provider) + '</p>';
        $('aiOut').querySelectorAll('pre').forEach(function (pre) {
          var b = document.createElement('button'); b.className = 'use-code'; b.textContent = 'Use this code';
          b.onclick = function () { if (confirm('Replace the code in the editor?')) setCode(pre.textContent.replace(/^Use this code/, '')); };
          pre.appendChild(b);
        });
      })
      .catch(function () { $('aiOut').innerHTML = '<p class="dim">Network error.</p>'; });
  }
  $('btnAi').onclick = function (e) { e.stopPropagation(); $('aiMenu').hidden = !$('aiMenu').hidden; };
  document.addEventListener('click', function (e) { if (!e.target.closest('.ide-dd')) $('aiMenu').hidden = true; });
  document.querySelectorAll('[data-ai]').forEach(function (b) {
    b.onclick = function () {
      $('aiMenu').hidden = true;
      var p = { action: b.dataset.ai };
      if (p.action === 'convert') { p.target = prompt('Convert to which language? (e.g. Python, Java, VB.NET, C#)', 'Python'); if (!p.target) return; }
      aiRequest(p);
    };
  });
  $('aiAsk').onsubmit = function (e) { e.preventDefault(); var q = $('aiQ').value.trim(); if (!q) return; $('aiQ').value = ''; aiRequest({ action: 'explain', question: q }); };

  /* ---------------- save / share / files ---------------- */
  function needLogin() { BW.toast('Sign in (free) to save and share your code.', 'info'); setTimeout(function () { location.href = cfg.loginUrl; }, 1200); }
  function save() {
    if (!cfg.authenticated) return needLogin();
    return BW.post(cfg.saveUrl, { id: current.id, title: $('titleInput').value, language: lang, code: getCode(), stdin: $('stdin').value, is_public: !!current.is_public }, { json: true })
      .then(function (d) {
        if (!d.ok) { BW.toast(d.error || 'Could not save', 'danger'); return null; }
        current.id = d.id; current.share_id = d.share_id;
        BW.toast('Saved', 'success', 1800);
        upsertFile({ id: d.id, title: $('titleInput').value, language: lang, share_id: d.share_id });
        return d;
      });
  }
  $('btnSave').onclick = save;
  $('btnShare').onclick = function () {
    if (!cfg.authenticated) return needLogin();
    current.is_public = true;
    var p = save();
    p && p.then(function (d) {
      if (!d) return;
      var url = d.share_url;
      (navigator.clipboard ? navigator.clipboard.writeText(url) : Promise.reject()).then(function () {
        BW.toast('Public link copied: ' + url, 'success', 7000);
      }, function () { prompt('Share this link:', url); });
    });
  };
  $('btnDownload').onclick = function () {
    var a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([getCode()], { type: 'text/plain' }));
    a.download = ($('titleInput').value || 'code').replace(/[^\w.-]+/g, '_') + '.' + langs[lang].filename.split('.').pop();
    a.click();
  };
  $('btnTheme').onclick = function () {
    var t = document.documentElement.getAttribute('data-theme') === 'light' ? 'dark' : 'light';
    document.documentElement.setAttribute('data-theme', t); safeSet('bw-ide-theme', t);
    if (editor) monaco.editor.setTheme(t === 'light' ? 'vs' : 'vs-dark');
  };
  var files = cfg.mine || [];
  function renderFiles() {
    $('filesList').innerHTML = files.length ? files.map(function (f) {
      return '<div class="ide-file' + (f.id === current.id ? ' active' : '') + '" data-id="' + f.id + '"><i class="fa-regular fa-file-code"></i><span class="bw-truncate">' + BW.esc(f.title) + '</span><small>' + BW.esc((langs[f.language] || {}).filename || f.language) + '</small><button class="del" data-del="' + f.id + '" title="Delete"><i class="fa-solid fa-trash"></i></button></div>';
    }).join('') : '<p class="dim" style="padding:.8rem;font-size:.8rem;">' + (cfg.authenticated ? 'Saved snippets appear here.' : 'Sign in to save snippets.') + '</p>';
    $('filesList').querySelectorAll('.ide-file').forEach(function (el) {
      el.onclick = function (e) {
        if (e.target.closest('[data-del]')) return;
        var f = files.find(function (x) { return String(x.id) === el.dataset.id; });
        if (f) location.href = cfg.shareBase + 's/' + f.share_id + '/';
      };
    });
    $('filesList').querySelectorAll('[data-del]').forEach(function (b) {
      b.onclick = function () {
        if (!confirm('Delete this snippet?')) return;
        BW.post(cfg.saveUrl, { id: +b.dataset.del, delete: true }, { json: true }).then(function () {
          files = files.filter(function (f) { return String(f.id) !== b.dataset.del; }); renderFiles();
        });
      };
    });
  }
  function upsertFile(f) {
    var i = files.findIndex(function (x) { return x.id === f.id; });
    if (i >= 0) files[i] = Object.assign(files[i], f); else files.unshift(f);
    renderFiles();
  }
  $('btnFiles').onclick = function () { $('filesPanel').hidden = !$('filesPanel').hidden; };
  $('btnNew').onclick = function () { current = { id: null }; $('titleInput').value = 'Untitled'; setCode(langs[lang].starter || ''); renderFiles(); };
  renderFiles();
  updateWhere();
  if (cfg.snippet && cfg.snippet.owner && !cfg.snippet.id) BW.toast('Viewing ' + cfg.snippet.owner + '\'s snippet — Save makes your own copy.', 'info', 6000);
  if (langs[lang].browser === 'html') { tab('preview'); renderPreview(initialCode()); }
})();
