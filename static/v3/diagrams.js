/* Bluewave Diagram Studio — prompt -> Mermaid -> scalable SVG, pan/zoom, export. */
(function () {
  'use strict';
  var cfg = JSON.parse(document.getElementById('dg-config').textContent);
  var $ = function (id) { return document.getElementById(id); };
  var icons = { erd: 'fa-table', flowchart: 'fa-diagram-next', sequence: 'fa-arrow-right-arrow-left', 'class': 'fa-sitemap',
    state: 'fa-circle-nodes', dfd: 'fa-shuffle', mindmap: 'fa-brain', gantt: 'fa-chart-gantt' };
  var examples = {
    erd: ['Hospital: patients, doctors, appointments, prescriptions', 'Online shop: customers place orders containing many products; payments', 'School: students enrol in many courses taught by teachers; exams and results'],
    flowchart: ['Input 3 marks, calculate the average and output Pass if average ≥ 50 else Fail', 'ATM withdrawal with PIN check (3 tries) and balance check', 'Linear search for a value in an array'],
    dfd: ['Level 0 DFD for a library loans system', 'Level 1 DFD for online food ordering'],
    sequence: ['User logs in: browser, web server, database, with wrong-password branch', 'Student submits an exam that is auto-graded by an AI service'],
    'class': ['Bank account system with SavingsAccount and CurrentAccount inheriting from Account', 'Shapes: Shape abstract class, Circle, Rectangle, area() polymorphism'],
    state: ['Traffic light controller', 'Order lifecycle: placed, paid, shipped, delivered, cancelled'],
    mindmap: ['Computer Science A-Level syllabus overview', 'Types of software'],
    gantt: ['6-week school project: research, design, build, test, document']
  };
  var kind = (cfg.diagram && cfg.diagram.type) || 'erd';
  var current = cfg.diagram ? { id: cfg.diagram.id, share_id: cfg.diagram.share_id, is_public: cfg.diagram.is_public } : { id: null };
  var lastEngine = '';
  var zoom = 1, panX = 40, panY = 40;

  /* ---------- type picker & examples ---------- */
  function renderTypes() {
    $('dgTypes').innerHTML = cfg.types.map(function (t) {
      return '<button class="dg-type' + (t.key === kind ? ' active' : '') + '" data-k="' + t.key + '"><i class="fa-solid ' + (icons[t.key] || 'fa-shapes') + '"></i>' + BW.esc(t.label.replace(' Diagram', '').replace('Entity Relationship', 'ERD (entity relationship)')) + '</button>';
    }).join('');
    $('dgTypes').querySelectorAll('[data-k]').forEach(function (b) { b.onclick = function () { kind = b.dataset.k; renderTypes(); renderExamples(); }; });
  }
  function renderExamples() {
    $('dgExamples').innerHTML = (examples[kind] || []).map(function (e) { return '<button type="button">' + BW.esc(e) + '</button>'; }).join('');
    $('dgExamples').querySelectorAll('button').forEach(function (b) { b.onclick = function () { $('dgPrompt').value = b.textContent; }; });
  }
  renderTypes(); renderExamples();

  /* ---------- mermaid rendering ---------- */
  function mermaidConfig() {
    var theme = $('dgTheme').value;
    if (document.documentElement.getAttribute('data-theme') === 'dark' && theme === 'default') theme = 'dark';
    return {
      startOnLoad: false, securityLevel: 'strict', theme: theme, look: $('dgLook').value,
      fontFamily: 'Plus Jakarta Sans, Inter, Arial, sans-serif',
      flowchart: { curve: $('dgCurve').value, htmlLabels: true, nodeSpacing: 45, rankSpacing: 55, useMaxWidth: false },
      er: { useMaxWidth: false, layoutDirection: 'TB', minEntityWidth: 120, entityPadding: 14 },
      sequence: { useMaxWidth: false, showSequenceNumbers: true },
      class: { useMaxWidth: false }, state: { useMaxWidth: false }, gantt: { useMaxWidth: false }, mindmap: { useMaxWidth: false }
    };
  }
  function withDirection(src) {
    var d = $('dgDir').value;
    if (!d) return src;
    return src.replace(/^(\s*)(flowchart|graph)\s+(TD|TB|LR|RL|BT)?/m, '$1$2 ' + d);
  }
  var renderSeq = 0, lastGood = '';
  function render(src, opts) {
    opts = opts || {};
    src = (src || '').trim();
    if (!src) return Promise.resolve();
    var my = ++renderSeq;
    mermaid.initialize(mermaidConfig());
    return mermaid.render('dg' + my, withDirection(src)).then(function (r) {
      if (my !== renderSeq) return;
      var canvas = $('dgCanvas');
      canvas.innerHTML = '<div class="dg-stage" id="dgStage">' + r.svg + '</div>';
      var svg = canvas.querySelector('svg');
      svg.removeAttribute('style');
      var vb = svg.viewBox && svg.viewBox.baseVal;
      if (vb && vb.width) { svg.setAttribute('width', vb.width); svg.setAttribute('height', vb.height); }
      $('dgErr').textContent = '';
      lastGood = src;
      if (opts.fit !== false) fit(); else applyTransform();
    }).catch(function (e) {
      if (my !== renderSeq) return;
      $('dgErr').textContent = 'Syntax: ' + String(e && (e.message || e.str) || e).split('\n')[0].slice(0, 120);
      document.querySelectorAll('[id^="ddg"]').forEach(function (n) { n.remove(); }); // mermaid error leftovers
    });
  }

  /* ---------- pan / zoom ---------- */
  function applyTransform() {
    var st = $('dgStage');
    if (st) st.style.transform = 'translate(' + panX + 'px,' + panY + 'px) scale(' + zoom + ')';
    $('zLevel').textContent = Math.round(zoom * 100) + '%';
  }
  function fit() {
    var st = $('dgStage'), svg = st && st.querySelector('svg');
    if (!svg) return;
    var cw = $('dgCanvas').clientWidth, ch = $('dgCanvas').clientHeight;
    var w = parseFloat(svg.getAttribute('width')) || svg.getBBox().width, h = parseFloat(svg.getAttribute('height')) || svg.getBBox().height;
    zoom = Math.min(2, Math.max(0.1, Math.min((cw - 60) / w, (ch - 90) / h)));
    panX = (cw - w * zoom) / 2; panY = Math.max(20, (ch - 60 - h * zoom) / 2);
    applyTransform();
  }
  function zoomAt(f, cx, cy) {
    var nz = Math.min(6, Math.max(0.1, zoom * f));
    if (cx == null) { cx = $('dgCanvas').clientWidth / 2; cy = $('dgCanvas').clientHeight / 2; }
    panX = cx - (cx - panX) * (nz / zoom); panY = cy - (cy - panY) * (nz / zoom);
    zoom = nz; applyTransform();
  }
  $('zIn').onclick = function () { zoomAt(1.2); };
  $('zOut').onclick = function () { zoomAt(1 / 1.2); };
  $('zFit').onclick = fit;
  $('z100').onclick = function () { zoom = 1; panX = 40; panY = 40; applyTransform(); };
  var canvas = $('dgCanvas'), drag = null;
  canvas.addEventListener('wheel', function (e) {
    e.preventDefault();
    var r = canvas.getBoundingClientRect();
    zoomAt(e.deltaY < 0 ? 1.1 : 1 / 1.1, e.clientX - r.left, e.clientY - r.top);
  }, { passive: false });
  canvas.addEventListener('pointerdown', function (e) { drag = { x: e.clientX - panX, y: e.clientY - panY }; canvas.classList.add('dragging'); canvas.setPointerCapture(e.pointerId); });
  canvas.addEventListener('pointermove', function (e) { if (!drag) return; panX = e.clientX - drag.x; panY = e.clientY - drag.y; applyTransform(); });
  canvas.addEventListener('pointerup', function () { drag = null; canvas.classList.remove('dragging'); });
  window.addEventListener('resize', function () { if ($('dgStage')) fit(); });

  /* ---------- generate ---------- */
  function busy(on) { $('dgBusy').hidden = !on; $('btnGen').disabled = on; $('btnRefine').disabled = on; }
  function generate(refine) {
    var prompt = $('dgPrompt').value.trim();
    if (!prompt) { BW.toast('Describe what the diagram should show.', 'warning'); $('dgPrompt').focus(); return; }
    busy(true);
    BW.post(cfg.generateUrl, { prompt: prompt, type: kind, refine: !!refine, current: $('dgSource').value }, { json: true }).then(function (d) {
      busy(false);
      if (!d.ok) { BW.toast(d.error || 'Generation failed', 'danger'); return; }
      $('dgSource').value = d.source;
      lastEngine = d.engine;
      $('dgEngine').textContent = d.engine === 'offline-template' ? (d.note || 'Generated with the offline template engine (AI unavailable).') : 'Drawn by ' + d.engine + '. Edit the source to tweak it.';
      if ($('dgTitle').value === 'Untitled diagram') $('dgTitle').value = prompt.slice(0, 60);
      render(d.source);
    }).catch(function () { busy(false); BW.toast('Network error', 'danger'); });
  }
  $('btnGen').onclick = function () { generate(false); };
  $('btnRefine').onclick = function () {
    if (!$('dgSource').value.trim()) return generate(false);
    generate(true);
  };
  $('dgPrompt').addEventListener('keydown', function (e) { if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') generate(false); });
  var srcTimer;
  $('dgSource').addEventListener('input', function () { clearTimeout(srcTimer); srcTimer = setTimeout(function () { render($('dgSource').value, { fit: false }); }, 450); });
  ['dgTheme', 'dgLook', 'dgDir', 'dgCurve'].forEach(function (id) { $(id).addEventListener('change', function () { render($('dgSource').value); }); });
  document.querySelectorAll('[data-theme-toggle]').forEach(function (b) { b.addEventListener('click', function () { setTimeout(function () { render($('dgSource').value, { fit: false }); }, 50); }); });

  /* ---------- export ---------- */
  function svgString() {
    var svg = document.querySelector('#dgStage svg');
    if (!svg) return null;
    var clone = svg.cloneNode(true);
    clone.setAttribute('xmlns', 'http://www.w3.org/2000/svg');
    var bg = $('dgTheme').value === 'dark' ? '#0f1729' : '#ffffff';
    clone.style.backgroundColor = bg;
    return new XMLSerializer().serializeToString(clone);
  }
  function download(blob, name) { var a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = name; a.click(); setTimeout(function () { URL.revokeObjectURL(a.href); }, 4000); }
  function fname(ext) { return ($('dgTitle').value || 'diagram').replace(/[^\w-]+/g, '_').slice(0, 60) + '.' + ext; }
  document.querySelectorAll('[data-export]').forEach(function (b) {
    b.onclick = function () {
      var what = b.dataset.export, s = svgString();
      if (what === 'mmd') return download(new Blob([$('dgSource').value], { type: 'text/plain' }), fname('mmd'));
      if (what === 'copy') { navigator.clipboard && navigator.clipboard.writeText($('dgSource').value); return BW.toast('Source copied', 'success', 1500); }
      if (!s) return BW.toast('Generate a diagram first.', 'warning');
      if (what === 'svg') return download(new Blob([s], { type: 'image/svg+xml' }), fname('svg'));
      var scale = what === 'png4' ? 4 : 2;
      var svg = document.querySelector('#dgStage svg');
      var w = parseFloat(svg.getAttribute('width')), h = parseFloat(svg.getAttribute('height'));
      var img = new Image();
      img.onload = function () {
        var c = document.createElement('canvas'); c.width = Math.ceil(w * scale); c.height = Math.ceil(h * scale);
        var ctx = c.getContext('2d');
        ctx.fillStyle = $('dgTheme').value === 'dark' ? '#0f1729' : '#ffffff'; ctx.fillRect(0, 0, c.width, c.height);
        ctx.drawImage(img, 0, 0, c.width, c.height);
        c.toBlob(function (blob) { download(blob, fname('png')); }, 'image/png');
      };
      img.onerror = function () { BW.toast('PNG export failed in this browser — use SVG.', 'warning'); };
      img.src = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(s);
    };
  });

  /* ---------- save / share / my diagrams ---------- */
  function needLogin() { BW.toast('Sign in (free) to save and share diagrams.', 'info'); setTimeout(function () { location.href = cfg.loginUrl; }, 1200); }
  function save() {
    if (!cfg.authenticated) { needLogin(); return Promise.resolve(null); }
    if (!$('dgSource').value.trim()) { BW.toast('Nothing to save yet.', 'warning'); return Promise.resolve(null); }
    return BW.post(cfg.saveUrl, { id: current.id, title: $('dgTitle').value, type: kind, source: $('dgSource').value,
      prompt: $('dgPrompt').value, engine: lastEngine, is_public: !!current.is_public }, { json: true }).then(function (d) {
      if (!d.ok) { BW.toast('Could not save', 'danger'); return null; }
      current.id = d.id; current.share_id = d.share_id;
      var i = mine.findIndex(function (m) { return m.id === d.id; });
      var item = { id: d.id, title: $('dgTitle').value, diagram_type: kind, share_id: d.share_id };
      if (i >= 0) mine[i] = item; else mine.unshift(item);
      renderMine();
      BW.toast('Saved', 'success', 1500);
      return d;
    });
  }
  $('btnSave').onclick = save;
  $('btnShare').onclick = function () {
    if (!cfg.authenticated) return needLogin();
    current.is_public = true;
    save().then(function (d) {
      if (!d) return;
      (navigator.clipboard ? navigator.clipboard.writeText(d.share_url) : Promise.reject()).then(function () {
        BW.toast('Public link copied: ' + d.share_url, 'success', 7000);
      }, function () { prompt('Share this link:', d.share_url); });
    });
  };
  document.addEventListener('keydown', function (e) { if ((e.ctrlKey || e.metaKey) && (e.key === 's' || e.key === 'S')) { e.preventDefault(); save(); } });
  var mine = cfg.mine || [];
  function renderMine() {
    $('dgMineWrap').hidden = !mine.length;
    $('dgMine').innerHTML = mine.map(function (m) {
      return '<div class="dg-mine-item" data-share="' + BW.esc(m.share_id) + '"><i class="fa-solid ' + (icons[m.diagram_type] || 'fa-shapes') + '"></i><span class="bw-truncate">' + BW.esc(m.title) + '</span><button class="del" data-del="' + m.id + '" title="Delete"><i class="fa-solid fa-trash"></i></button></div>';
    }).join('');
    $('dgMine').querySelectorAll('.dg-mine-item').forEach(function (el) {
      el.onclick = function (e) {
        var del = e.target.closest('[data-del]');
        if (del) {
          e.stopPropagation();
          if (!confirm('Delete this diagram?')) return;
          BW.post(cfg.saveUrl, { id: +del.dataset.del, delete: true }, { json: true }).then(function () {
            mine = mine.filter(function (m) { return String(m.id) !== del.dataset.del; }); renderMine();
          });
          return;
        }
        location.href = cfg.shareBase + 'd/' + el.dataset.share + '/';
      };
    });
  }
  renderMine();

  /* ---------- init ---------- */
  if (cfg.diagram) {
    $('dgTitle').value = cfg.diagram.title;
    $('dgPrompt').value = cfg.diagram.prompt || '';
    $('dgSource').value = cfg.diagram.source;
    render(cfg.diagram.source);
    if (!cfg.diagram.id) BW.toast('Viewing a shared diagram — Save makes your own copy.', 'info', 5000);
  }
})();
