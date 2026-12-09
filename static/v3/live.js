/* Bluewave live classroom — WebRTC mesh with "perfect negotiation",
   signalling over Django Channels. Optional Jitsi/JaaS for big lectures. */
(function () {
  'use strict';
  var cfg = JSON.parse(document.getElementById('live-config').textContent);
  var $ = function (id) { return document.getElementById(id); };
  var grid = $('lvGrid');
  var ws = null, myPeer = null, localStream = null, screenStream = null, cameraTrack = null;
  var peers = {}; // peerId -> {pc, name, isHost, state, tile, makingOffer, ignoreOffer, polite}
  var state = { audio: true, video: true, hand: false, screen: false };
  var saver = false, unread = 0, joinedAt = null, recorder = null, recChunks = [];
  var leaving = false;

  /* ---------------- Jitsi / JaaS mode ---------------- */
  if (cfg.provider === 'jitsi' && cfg.jitsiDomain) {
    $('lvPrejoin').hidden = true;
    $('lvBar').hidden = true;
    grid.hidden = true;
    var box = $('jitsiContainer');
    box.hidden = false;
    var s = document.createElement('script');
    var isJaaS = cfg.jitsiDomain === '8x8.vc';
    s.src = 'https://' + cfg.jitsiDomain + '/' + (isJaaS ? cfg.jitsiRoom.split('/')[0] + '/' : '') + 'external_api.js';
    s.onload = function () {
      var api = new window.JitsiMeetExternalAPI(cfg.jitsiDomain, {
        roomName: cfg.jitsiRoom, parentNode: box, jwt: cfg.jaasJwt || undefined,
        userInfo: { displayName: cfg.name },
        configOverwrite: { prejoinPageEnabled: true, startWithAudioMuted: !cfg.isHost, disableDeepLinking: true },
        interfaceConfigOverwrite: { MOBILE_APP_PROMO: false }
      });
      api.addListener('readyToClose', function () { window.location.href = cfg.leaveUrl; });
      startClock();
    };
    s.onerror = function () { BW.toast('Could not load the conference service. Check JITSI_DOMAIN / JAAS settings.', 'danger', 10000); };
    document.head.appendChild(s);
    return;
  }

  /* ---------------- helpers ---------------- */
  function initials(n) { return (n || '?').split(/\s+/).map(function (p) { return p[0]; }).join('').slice(0, 2).toUpperCase(); }
  function send(msg) { if (ws && ws.readyState === 1) ws.send(JSON.stringify(msg)); }
  function startClock() {
    joinedAt = Date.now();
    setInterval(function () {
      var s = Math.floor((Date.now() - joinedAt) / 1000);
      $('lvClock').textContent = (s >= 3600 ? Math.floor(s / 3600) + ':' : '') + String(Math.floor(s % 3600 / 60)).padStart(2, '0') + ':' + String(s % 60).padStart(2, '0');
    }, 1000);
  }
  function layout() {
    var n = grid.children.length;
    var w = window.innerWidth;
    var cols = n <= 1 ? 1 : n <= 4 ? 2 : n <= 9 ? 3 : 4;
    if (w < 640) cols = n <= 1 ? 1 : n <= 6 ? (n <= 2 ? 1 : 2) : 2;
    grid.style.setProperty('--cols', cols);
    $('lvCount').textContent = n;
    renderPeople();
  }
  window.addEventListener('resize', layout);

  function makeTile(id, name, isMe, isHost) {
    var t = document.createElement('div');
    t.className = 'lv-tile' + (isMe ? ' me' : '');
    t.id = 'tile-' + btoa(unescape(encodeURIComponent(id))).replace(/[^a-z0-9]/gi, '');
    t.innerHTML = '<video autoplay playsinline' + (isMe ? ' muted' : '') + '></video><div class="lv-avatar">' + BW.esc(initials(name)) + '</div>' +
      '<div class="lv-name">' + (isHost ? '<i class="fa-solid fa-crown host"></i>' : '') + '<span class="bw-truncate">' + BW.esc(name) + (isMe ? ' (you)' : '') + '</span><i class="fa-solid fa-microphone-slash" hidden></i></div>' +
      '<div class="lv-hand" hidden>✋</div>' +
      '<div class="lv-tile-actions"><button title="Fit / fill" data-fit><i class="fa-solid fa-expand"></i></button><button title="Spotlight" data-spot><i class="fa-solid fa-thumbtack"></i></button></div>';
    t.querySelector('[data-fit]').onclick = function () { t.classList.toggle('contain'); };
    t.querySelector('[data-spot]').onclick = function () {
      var on = !t.classList.contains('spot');
      grid.querySelectorAll('.lv-tile.spot').forEach(function (x) { x.classList.remove('spot'); });
      if (on) t.classList.add('spot');
    };
    grid.appendChild(t);
    layout();
    return t;
  }
  function applyState(tile, st) {
    if (!tile || !st) return;
    tile.querySelector('.fa-microphone-slash').hidden = st.audio !== false;
    tile.querySelector('.lv-hand').hidden = !st.hand;
    tile.classList.toggle('screen', !!st.screen);
    var v = tile.querySelector('video');
    tile.classList.toggle('has-video', st.video !== false || !!st.screen ? !!(v.srcObject && v.srcObject.getVideoTracks().length) : false);
  }

  /* ---------------- local media ---------------- */
  var meTile = null;
  function getMedia(wantAudio, wantVideo) {
    var video = wantVideo ? { width: { ideal: 640 }, height: { ideal: 360 }, frameRate: { ideal: 24 } } : false;
    return navigator.mediaDevices.getUserMedia({ audio: wantAudio ? { echoCancellation: true, noiseSuppression: true } : false, video: video })
      .catch(function () { return wantVideo ? navigator.mediaDevices.getUserMedia({ audio: wantAudio, video: false }) : Promise.reject(); })
      .catch(function () { return new MediaStream(); });
  }
  function preview() {
    if (!navigator.mediaDevices) { $('preMsg').textContent = 'This browser cannot access camera/mic — you can still join and chat.'; localStream = new MediaStream(); return; }
    getMedia(true, true).then(function (s) {
      localStream = s;
      $('preview').srcObject = s;
      cameraTrack = s.getVideoTracks()[0] || null;
      if (!s.getAudioTracks().length) { $('preMic').checked = false; $('preMsg').textContent = 'No microphone found / permission denied.'; }
      if (!cameraTrack) { $('preCam').checked = false; }
    });
  }
  preview();
  $('preMic').onchange = function () { localStream && localStream.getAudioTracks().forEach(function (t) { t.enabled = $('preMic').checked; }); };
  $('preCam').onchange = function () { localStream && localStream.getVideoTracks().forEach(function (t) { t.enabled = $('preCam').checked; }); };

  $('btnJoin').onclick = function () {
    if (!localStream) localStream = new MediaStream();
    state.audio = $('preMic').checked && localStream.getAudioTracks().length > 0;
    state.video = $('preCam').checked && localStream.getVideoTracks().length > 0;
    localStream.getAudioTracks().forEach(function (t) { t.enabled = state.audio; });
    localStream.getVideoTracks().forEach(function (t) { t.enabled = state.video; });
    $('lvPrejoin').hidden = true;
    meTile = makeTile('me', cfg.name, true, cfg.isHost);
    meTile.querySelector('video').srcObject = localStream;
    applyState(meTile, state);
    refreshButtons();
    connect();
    startClock();
    monitorSpeaking(localStream, meTile);
  };

  /* ---------------- signalling ---------------- */
  var retries = 0;
  function connect() {
    ws = new WebSocket((location.protocol === 'https:' ? 'wss://' : 'ws://') + location.host + '/ws/live/' + cfg.room + '/');
    ws.onopen = function () { retries = 0; $('lvNet').className = 'lv-net'; };
    ws.onclose = function (e) {
      if (leaving) return;
      if (e.code === 4403 || e.code === 4401) { BW.toast('You are not allowed in this room.', 'danger'); return; }
      $('lvNet').className = 'lv-net bad';
      if (retries++ < 8) setTimeout(connect, 1000 * Math.min(8, retries));
    };
    ws.onmessage = function (ev) { handle(JSON.parse(ev.data)); };
  }
  function handle(m) {
    switch (m.type) {
      case 'welcome':
        myPeer = m.peer;
        Object.keys(peers).forEach(closePeer); // fresh start after reconnect
        send({ type: 'join', state: state });
        break;
      case 'peer-joined':
        if (Object.keys(peers).length + 1 >= cfg.maxParticipants && !cfg.isHost) { /* room full: still connect, host decides */ }
        ensurePeer(m.peer, m.name, m.isHost, m.state);
        send({ type: 'hello', to: m.peer, state: state });
        sys(m.name + ' joined');
        break;
      case 'hello':
        ensurePeer(m.from, m.name, m.isHost, m.state);
        break;
      case 'signal':
        onSignal(m.from, m.name, m.isHost, m.data);
        break;
      case 'peer-left':
        if (peers[m.peer]) { sys(peers[m.peer].name + ' left'); closePeer(m.peer); }
        break;
      case 'state':
        if (peers[m.peer]) { peers[m.peer].state = m.state; applyState(peers[m.peer].tile, m.state); renderPeople(); }
        break;
      case 'chat': chat(m); break;
      case 'reaction': floatEmoji(m.peer === myPeer ? meTile : (peers[m.peer] || {}).tile, m.emoji); break;
      case 'mute-all':
        if (!cfg.isHost && state.audio) { toggleMic(); BW.toast(m.by + ' muted everyone.', 'info'); }
        break;
      case 'lower-hands':
        if (state.hand) { state.hand = false; pushState(); }
        break;
      case 'kick':
        if (m.peer === myPeer) { BW.toast('The host removed you from the class.', 'warning'); leave(true); }
        break;
      case 'end':
        BW.toast('The host ended the class.', 'info');
        setTimeout(function () { leave(true); }, 1200);
        break;
    }
  }

  function ensurePeer(id, name, isHost, st) {
    if (!id || id === myPeer) return null;
    var p = peers[id];
    if (p) { if (st) { p.state = st; applyState(p.tile, st); } return p; }
    var pc = new RTCPeerConnection({ iceServers: cfg.iceServers });
    p = peers[id] = { pc: pc, name: name || 'Guest', isHost: !!isHost, state: st || {}, makingOffer: false, ignoreOffer: false, polite: myPeer > id };
    p.tile = makeTile(id, p.name, false, p.isHost);
    applyState(p.tile, p.state);
    var remote = new MediaStream();
    p.tile.querySelector('video').srcObject = remote;
    localStream.getTracks().forEach(function (t) { pc.addTrack(t, localStream); });
    if (screenStream) {
      var vs = pc.getSenders().find(function (s) { return s.track && s.track.kind === 'video'; });
      if (vs) vs.replaceTrack(screenStream.getVideoTracks()[0]); else pc.addTrack(screenStream.getVideoTracks()[0], localStream);
    }
    pc.ontrack = function (e) {
      if (!remote.getTracks().includes(e.track)) remote.addTrack(e.track);
      e.track.onunmute = function () { applyState(p.tile, p.state); };
      if (e.track.kind === 'audio') monitorSpeaking(remote, p.tile);
      applyState(p.tile, p.state);
    };
    pc.onicecandidate = function (e) { if (e.candidate) send({ type: 'signal', to: id, data: { candidate: e.candidate } }); };
    pc.onnegotiationneeded = function () {
      p.makingOffer = true;
      pc.setLocalDescription().then(function () {
        send({ type: 'signal', to: id, data: { description: pc.localDescription } });
      }).catch(function () {}).then(function () { p.makingOffer = false; });
    };
    pc.onconnectionstatechange = function () {
      if (pc.connectionState === 'failed') { pc.restartIce && pc.restartIce(); }
      updateNet();
    };
    applyBitrate(p);
    return p;
  }
  function onSignal(from, name, isHost, data) {
    var p = ensurePeer(from, name, isHost);
    if (!p || !data) return;
    var pc = p.pc;
    if (data.description) {
      var d = data.description;
      var collision = d.type === 'offer' && (p.makingOffer || pc.signalingState !== 'stable');
      p.ignoreOffer = !p.polite && collision;
      if (p.ignoreOffer) return;
      pc.setRemoteDescription(d).then(function () {
        if (d.type === 'offer') {
          return pc.setLocalDescription().then(function () { send({ type: 'signal', to: from, data: { description: pc.localDescription } }); });
        }
      }).catch(function (e) { console.warn('sdp', e); });
    } else if (data.candidate) {
      pc.addIceCandidate(data.candidate).catch(function (e) { if (!p.ignoreOffer) console.warn('ice', e); });
    }
  }
  function closePeer(id) {
    var p = peers[id];
    if (!p) return;
    try { p.pc.close(); } catch (e) { /* ignore */ }
    p.tile && p.tile.remove();
    delete peers[id];
    layout();
  }
  function applyBitrate(p) {
    var max = saver ? 150000 : (Object.keys(peers).length > 4 ? 300000 : 700000);
    p.pc.getSenders().forEach(function (s) {
      if (!s.track || s.track.kind !== 'video' || !s.getParameters) return;
      var prm = s.getParameters();
      if (!prm.encodings || !prm.encodings.length) prm.encodings = [{}];
      prm.encodings[0].maxBitrate = state.screen ? Math.max(max, 1200000) : max;
      s.setParameters(prm).catch(function () {});
    });
  }
  function updateNet() {
    var states = Object.keys(peers).map(function (k) { return peers[k].pc.connectionState; });
    var bad = states.filter(function (s) { return s === 'failed' || s === 'disconnected'; }).length;
    $('lvNet').className = 'lv-net' + (bad ? (bad === states.length ? ' bad' : ' weak') : '');
  }

  /* ---------------- controls ---------------- */
  function pushState() { send({ type: 'state', state: state }); applyState(meTile, state); refreshButtons(); renderPeople(); }
  function refreshButtons() {
    $('btnMic').className = 'lv-btn' + (state.audio ? '' : ' off');
    $('btnMic').querySelector('i').className = 'fa-solid ' + (state.audio ? 'fa-microphone' : 'fa-microphone-slash');
    $('btnCam').className = 'lv-btn' + (state.video ? '' : ' off');
    $('btnCam').querySelector('i').className = 'fa-solid ' + (state.video ? 'fa-video' : 'fa-video-slash');
    $('btnShare').className = 'lv-btn' + (state.screen ? ' on' : '');
    $('btnHand').className = 'lv-btn' + (state.hand ? ' on' : '');
    $('btnSaver').className = 'lv-btn' + (saver ? ' on' : '');
  }
  function toggleMic() {
    var tracks = localStream.getAudioTracks();
    if (!tracks.length) { BW.toast('No microphone available.', 'warning'); return; }
    state.audio = !state.audio;
    tracks.forEach(function (t) { t.enabled = state.audio; });
    pushState();
  }
  function toggleCam() {
    var tracks = localStream.getVideoTracks();
    if (!tracks.length) {
      getMedia(false, true).then(function (s) {
        var t = s.getVideoTracks()[0];
        if (!t) { BW.toast('No camera available.', 'warning'); return; }
        cameraTrack = t; localStream.addTrack(t);
        Object.keys(peers).forEach(function (k) { peers[k].pc.addTrack(t, localStream); applyBitrate(peers[k]); });
        meTile.querySelector('video').srcObject = localStream;
        state.video = true; pushState();
      });
      return;
    }
    state.video = !state.video;
    tracks.forEach(function (t) { t.enabled = state.video; });
    pushState();
  }
  function replaceVideo(track) {
    Object.keys(peers).forEach(function (k) {
      var pc = peers[k].pc;
      var sender = pc.getSenders().find(function (s) { return s.track && s.track.kind === 'video'; }) ||
        pc.getSenders().find(function (s) { return !s.track; });
      if (sender) sender.replaceTrack(track); else if (track) pc.addTrack(track, localStream);
      applyBitrate(peers[k]);
    });
  }
  function toggleShare() {
    if (!cfg.isHost && !cfg.allowStudentShare) { BW.toast('The host has disabled screen sharing for students.', 'warning'); return; }
    if (state.screen) { stopShare(); return; }
    if (!navigator.mediaDevices.getDisplayMedia) { BW.toast('Screen sharing is not supported on this device.', 'warning'); return; }
    navigator.mediaDevices.getDisplayMedia({ video: { frameRate: 15 }, audio: false }).then(function (s) {
      screenStream = s;
      var track = s.getVideoTracks()[0];
      track.contentHint = 'detail';
      track.onended = stopShare;
      replaceVideo(track);
      meTile.querySelector('video').srcObject = s;
      state.screen = true; pushState();
    }).catch(function () {});
  }
  function stopShare() {
    if (!screenStream) return;
    screenStream.getTracks().forEach(function (t) { t.stop(); });
    screenStream = null;
    replaceVideo(cameraTrack || null);
    meTile.querySelector('video').srcObject = localStream;
    state.screen = false; pushState();
  }
  $('btnMic').onclick = toggleMic;
  $('btnCam').onclick = toggleCam;
  $('btnShare').onclick = toggleShare;
  $('btnHand').onclick = function () { state.hand = !state.hand; pushState(); if (state.hand) BW.toast('Hand raised ✋', 'info', 2500); };
  $('btnSaver').onclick = function () {
    saver = !saver;
    Object.keys(peers).forEach(function (k) { applyBitrate(peers[k]); });
    refreshButtons();
    BW.toast(saver ? 'Data saver on — lower video quality.' : 'Data saver off.', 'info', 2500);
  };
  ['👍', '👏', '😂', '🎉', '❤️', '🤔', '💡'].forEach(function (e) {
    var b = document.createElement('button'); b.textContent = e;
    b.onclick = function () { send({ type: 'reaction', emoji: e }); $('reactMenu').hidden = true; };
    $('reactMenu').appendChild(b);
  });
  $('btnReact').onclick = function (ev) { ev.stopPropagation(); $('reactMenu').hidden = !$('reactMenu').hidden; };
  document.addEventListener('click', function (e) {
    if (!e.target.closest('.lv-react')) document.querySelectorAll('.lv-react-menu').forEach(function (m) { m.hidden = true; });
  });
  function floatEmoji(tile, emoji) {
    if (!tile) return;
    var el = document.createElement('div'); el.className = 'lv-float-emoji'; el.textContent = emoji;
    tile.appendChild(el); setTimeout(function () { el.remove(); }, 2300);
  }
  document.addEventListener('keydown', function (e) {
    if (e.target.closest('input, textarea') || !meTile) return;
    if (e.key === 'm' || e.key === 'M') toggleMic();
    if (e.key === 'v' || e.key === 'V') toggleCam();
    if (e.key === 'h' || e.key === 'H') $('btnHand').click();
  });

  /* ---------------- host controls ---------------- */
  if (cfg.isHost) {
    $('btnHost').onclick = function (ev) { ev.stopPropagation(); $('hostMenu').hidden = !$('hostMenu').hidden; };
    $('hostMenu').querySelectorAll('[data-host]').forEach(function (b) {
      b.onclick = function () {
        var a = b.dataset.host;
        $('hostMenu').hidden = true;
        if (a === 'record') return toggleRecord();
        if (a === 'end') {
          if (!confirm('End the class for everyone?')) return;
          send({ type: 'end' });
          BW.post(cfg.endUrl, {}).then(function () { leave(true); });
          return;
        }
        send({ type: a });
        BW.toast(a === 'mute-all' ? 'Everyone has been muted.' : 'All hands lowered.', 'success', 2500);
      };
    });
  }
  function toggleRecord() {
    if (recorder) { recorder.stop(); return; }
    if (!navigator.mediaDevices.getDisplayMedia || !window.MediaRecorder) { BW.toast('Recording is not supported in this browser.', 'warning'); return; }
    navigator.mediaDevices.getDisplayMedia({ video: { frameRate: 15 }, audio: true, preferCurrentTab: true }).then(function (s) {
      var mic = localStream.getAudioTracks()[0];
      var tracks = s.getTracks().concat(mic ? [mic.clone()] : []);
      var mixed = new MediaStream(tracks);
      recChunks = [];
      recorder = new MediaRecorder(mixed, { mimeType: MediaRecorder.isTypeSupported('video/webm;codecs=vp9,opus') ? 'video/webm;codecs=vp9,opus' : 'video/webm' });
      recorder.ondataavailable = function (e) { if (e.data.size) recChunks.push(e.data); };
      recorder.onstop = function () {
        s.getTracks().forEach(function (t) { t.stop(); });
        var blob = new Blob(recChunks, { type: 'video/webm' });
        var a = document.createElement('a');
        a.href = URL.createObjectURL(blob);
        a.download = 'bluewave-class-' + new Date().toISOString().slice(0, 16).replace(/[:T]/g, '-') + '.webm';
        a.click();
        recorder = null; $('recLabel').textContent = 'Record (saves to this device)';
        BW.toast('Recording saved. Upload it and paste the link as the session recording.', 'success', 8000);
      };
      s.getVideoTracks()[0].onended = function () { recorder && recorder.state !== 'inactive' && recorder.stop(); };
      recorder.start(1000);
      $('recLabel').textContent = 'Stop recording';
      BW.toast('Recording… choose "Stop recording" in Host menu when done.', 'info', 5000);
    }).catch(function () {});
  }

  /* ---------------- chat & people ---------------- */
  var panel = $('lvPanel');
  function openPanel(tab) {
    panel.hidden = false;
    panel.querySelectorAll('.lv-tabs [data-tab]').forEach(function (b) { b.classList.toggle('active', b.dataset.tab === tab); });
    panel.querySelectorAll('[data-pane]').forEach(function (p) { p.hidden = p.dataset.pane !== tab; });
    if (tab === 'chat') { unread = 0; $('chatBadge').hidden = true; $('lvChatInput').focus(); }
  }
  $('btnChat').onclick = function () { panel.hidden ? openPanel('chat') : (panel.hidden = true); };
  $('lvPanelClose').onclick = function () { panel.hidden = true; };
  panel.querySelectorAll('.lv-tabs [data-tab]').forEach(function (b) { b.onclick = function () { openPanel(b.dataset.tab); }; });
  if (!cfg.allowChat && !cfg.isHost) { $('lvChatForm').hidden = true; }
  $('lvChatForm').onsubmit = function (e) {
    e.preventDefault();
    var v = $('lvChatInput').value.trim();
    if (!v) return;
    send({ type: 'chat', text: v });
    $('lvChatInput').value = '';
  };
  function chat(m) {
    var box = $('lvChat');
    var div = document.createElement('div');
    div.className = 'lv-msg' + (m.peer === myPeer ? ' mine' : '');
    div.innerHTML = '<b>' + BW.esc(m.name) + (m.isHost ? ' · host' : '') + '</b>' + BW.md(m.text);
    box.appendChild(div);
    box.scrollTop = box.scrollHeight;
    if (panel.hidden || panel.querySelector('[data-pane=chat]').hidden) {
      unread++; $('chatBadge').textContent = unread; $('chatBadge').hidden = false;
    }
  }
  function sys(text) {
    var d = document.createElement('div'); d.className = 'lv-sys'; d.textContent = text;
    $('lvChat').appendChild(d);
  }
  function renderPeople() {
    var list = [{ id: myPeer, name: cfg.name + ' (you)', isHost: cfg.isHost, state: state }].concat(
      Object.keys(peers).map(function (k) { return { id: k, name: peers[k].name, isHost: peers[k].isHost, state: peers[k].state || {} }; }));
    $('lvPeople').innerHTML = list.map(function (p) {
      return '<div class="lv-person"><span class="bw-avatar">' + BW.esc(initials(p.name)) + '</span><span>' + BW.esc(p.name) + (p.isHost ? ' <i class="fa-solid fa-crown" style="color:#fbbf24"></i>' : '') + '</span>' +
        (p.state.hand ? '✋ ' : '') + (p.state.audio === false ? '<i class="fa-solid fa-microphone-slash" style="color:#f87171"></i>' : '') +
        (cfg.isHost && p.id !== myPeer ? ' <button data-kick="' + BW.esc(p.id) + '">Remove</button>' : '') + '</div>';
    }).join('');
    $('lvPeople').querySelectorAll('[data-kick]').forEach(function (b) {
      b.onclick = function () { if (confirm('Remove this person from the class?')) send({ type: 'kick', peer: b.dataset.kick }); };
    });
  }

  /* ---------------- speaking indicator ---------------- */
  var audioCtx = null;
  function monitorSpeaking(stream, tile) {
    try {
      if (!stream.getAudioTracks().length) return;
      audioCtx = audioCtx || new (window.AudioContext || window.webkitAudioContext)();
      var src = audioCtx.createMediaStreamSource(stream);
      var an = audioCtx.createAnalyser(); an.fftSize = 512;
      src.connect(an);
      var data = new Uint8Array(an.frequencyBinCount);
      (function loop() {
        if (!tile.isConnected) return;
        an.getByteFrequencyData(data);
        var avg = data.reduce(function (a, b) { return a + b; }, 0) / data.length;
        tile.classList.toggle('speaking', avg > 18);
        setTimeout(loop, 200);
      })();
    } catch (e) { /* ignore */ }
  }

  /* ---------------- leave ---------------- */
  function leave(go) {
    leaving = true;
    Object.keys(peers).forEach(closePeer);
    if (localStream) localStream.getTracks().forEach(function (t) { t.stop(); });
    if (screenStream) screenStream.getTracks().forEach(function (t) { t.stop(); });
    try { ws && ws.close(); } catch (e) { /* ignore */ }
    if (go) window.location.href = cfg.leaveUrl;
  }
  $('btnLeave').onclick = function () { leave(true); };
  window.addEventListener('beforeunload', function () { leave(false); });
})();
