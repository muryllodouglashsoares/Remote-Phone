/* Área Controle: mídia, volume, mudo e brilho. */
(function () {
  "use strict";
  var PR = window.PR, $ = PR.$;

  function fill(el) { el.style.setProperty("--p", el.value + "%"); }

  // Envia no máximo uma requisição por vez; só o último valor importa.
  function coalescer(send) {
    var busy = false, pending = null;
    function run(value) {
      busy = true;
      send(value).then(null, PR.fail).then(function () {
        busy = false;
        if (pending !== null) { var v = pending; pending = null; run(v); }
      });
    }
    return function (value) { if (busy) pending = value; else run(value); };
  }

  function bindSlider(cfg) {
    var el = $(cfg.input), out = $(cfg.output), lastTouch = 0;
    var push = coalescer(function (v) {
      return PR.conn.api(cfg.path, "POST", { level: v }).then(function (r) { cfg.after && cfg.after(r); });
    });
    function show(v) { el.value = v; out.textContent = v; fill(el); }
    el.addEventListener("input", function () {
      lastTouch = Date.now(); show(el.value); push(+el.value);
    });
    $(cfg.up).addEventListener("click", function () { step(+cfg.step); });
    $(cfg.down).addEventListener("click", function () { step(-cfg.step); });
    function step(delta) {
      PR.buzz(6); lastTouch = Date.now();
      var v = Math.max(0, Math.min(100, (+el.value || 0) + delta));
      show(v); push(v);
    }
    return {
      // Não sobrescreve o valor enquanto o usuário mexe (ou logo depois).
      sync: function (v) { if (Date.now() - lastTouch > 1200) show(v); },
      show: show
    };
  }

  var vol = bindSlider({ input: "#vol", output: "#vol-v", up: "#vol-up", down: "#vol-down", step: 5, path: "/volume",
    after: function (r) { setMuted(r.muted); } });
  var bri = bindSlider({ input: "#bri", output: "#bri-v", up: "#bri-up", down: "#bri-down", step: 10, path: "/brightness" });

  function setMuted(m) {
    var b = $("#mute");
    b.setAttribute("aria-pressed", m ? "true" : "false");
    b.setAttribute("aria-label", m ? "Reativar som" : "Silenciar");
    $("#mute-ic").innerHTML = '<use href="/icons.svg#i-' + (m ? "volume-x" : "volume-2") + '"/>';
  }

  $("#mute").addEventListener("click", function () {
    PR.buzz(10);
    var next = $("#mute").getAttribute("aria-pressed") !== "true";
    setMuted(next);  // resposta imediata; o servidor confirma
    PR.conn.api("/mute", "POST", { muted: next }).then(function (r) { setMuted(r.muted); }, function (e) { setMuted(!next); PR.fail(e); });
  });

  PR.$$("[data-media]").forEach(function (b) {
    b.addEventListener("click", function () {
      PR.buzz(12);
      PR.conn.api("/media", "POST", { action: b.getAttribute("data-media") }).then(null, PR.fail);
    });
  });

  // ---------- faixa atual (consulta leve, só com a área Controle visível) ----------
  var TL = PR.timeline, T = PR.tiles;
  var nowTimer, lastNow = "", coverId = "", coverUrl = "", coverSeq = 0, appIconId = "";
  function setPlay(status) {
    var playing = status === "playing", known = status === "playing" || status === "paused" || status === "stopped";
    $("#ic-play").style.display = known && playing ? "none" : "";
    $("#ic-pause").style.display = known && !playing ? "none" : "";
    $("#play").setAttribute("aria-label", playing ? "Pausar" : "Tocar");
  }
  // Capa do álbum: só é baixada quando o id muda; se falhar, a próxima consulta tenta de novo.
  function showCover(url) {
    var img = $("#now-cover");
    if (url) img.src = url; else img.removeAttribute("src");
    img.hidden = !url;
    $("#now-art").classList.toggle("has-cover", !!url);
    if (coverUrl) URL.revokeObjectURL(coverUrl);
    coverUrl = url || "";
  }
  function setCover(id) {
    id = id || "";
    if (id === coverId) return;
    coverId = id;
    var seq = ++coverSeq;
    if (!id) { showCover(""); return; }
    PR.conn.api("/nowplaying/cover").then(function (blob) {
      if (seq === coverSeq) showCover(URL.createObjectURL(blob));  // a faixa pode ter mudado durante o download
    }, function () { if (seq === coverSeq) { coverId = ""; showCover(""); } });
  }
  // Logo do app que está tocando (só quando o notebook o reconhece no catálogo de apps).
  function setAppIcon(id) {
    id = id || "";
    var img = $("#now-app-ic");
    if (id === appIconId) return;
    appIconId = id; img.hidden = true; img.removeAttribute("src");
    if (!id) return;
    T.icon("a", id, function (url) { if (appIconId === id && url) { img.src = url; img.hidden = false; } });
  }
  function renderNow(n) {
    var card = $("#now");
    card.hidden = !n.supported;
    $("#control").classList.toggle("no-now", !n.supported);
    if (!n.supported) { setCover(""); setAppIcon(""); setPlay("unknown"); return; }
    setCover(n.available ? n.cover : "");
    card.classList.toggle("idle", !n.available);
    $("#now-title").textContent = n.available ? (n.title || n.app || "Reproduzindo") : "Nada tocando";
    $("#now-sub").textContent = n.available ? (n.artist || "") : "Abra um player no notebook";
    var app = n.available && n.app ? n.app : "";
    $("#now-app").hidden = !app;
    $("#now-app-name").textContent = app;
    setAppIcon(app ? n.app_id : "");
    setPlay(n.available ? n.status : "unknown");
  }

  // ---------- barra de progresso ----------
  var seekBox = $("#seek"), seekEl = $("#seek-bar"), curEl = $("#seek-cur"), durEl = $("#seek-dur");
  var tl = null, dragging = false, guardUntil = 0, tickTimer, seekShown = false;
  function paintSeek() {
    if (!seekShown) return;
    seekBox.classList.toggle("no-timeline", !tl);
    seekEl.disabled = !tl || !tl.seekable;
    if (!tl) {  // o player não informa duração/posição: barra indisponível, sem valores inventados
      seekEl.max = 1; seekEl.value = 0; seekEl.style.setProperty("--p", "0%");
      curEl.textContent = durEl.textContent = TL.fmt(null);
      return;
    }
    if (+seekEl.max !== tl.dur) seekEl.max = tl.dur;
    var pos = dragging ? +seekEl.value : TL.position(tl, Date.now());
    if (!dragging) seekEl.value = pos;
    curEl.textContent = TL.fmt(pos);
    durEl.textContent = TL.fmt(tl.dur);
    seekEl.style.setProperty("--p", (pos / tl.dur * 100).toFixed(2) + "%");
  }
  function seekLoop() {  // o relógio local só roda com a música tocando e a área Controle visível
    clearInterval(tickTimer);
    paintSeek();
    if (tl && tl.playing && PR.view === "control" && !document.hidden && PR.conn.state() === "online") tickTimer = setInterval(paintSeek, 250);
  }
  function syncTimeline(n) {
    seekShown = !!(n.supported && n.available);
    seekBox.hidden = !seekShown;
    if (!seekShown) { tl = null; clearInterval(tickTimer); return; }
    var key = [n.app, n.title, n.artist, n.cover].join("|");
    tl = TL.sync(tl, { key: key, timeline: n.timeline, playing: n.status === "playing" }, Date.now(), guardUntil);
    seekLoop();
  }
  seekEl.addEventListener("input", function () {  // arrastando: mostra o tempo escolhido, sem enviar nada ainda
    dragging = true; PR.buzz(4);
    curEl.textContent = TL.fmt(+seekEl.value);
    seekEl.style.setProperty("--p", (tl ? +seekEl.value / tl.dur * 100 : 0).toFixed(2) + "%");
  });
  seekEl.addEventListener("change", function () {  // soltou: envia a nova posição ao player
    dragging = false;
    if (!tl || !tl.seekable) { paintSeek(); return; }
    var ms = Math.round(+seekEl.value), now = Date.now();
    tl = TL.seeked(tl, ms, now); guardUntil = now + 1500;
    seekLoop();
    PR.conn.api("/nowplaying/seek", "POST", { position_ms: ms }).then(function () { setTimeout(pollNow, 700); },
      function (e) { guardUntil = 0; PR.fail(e); pollNow(); });
  });
  function endDrag() { if (dragging) { dragging = false; paintSeek(); } }
  seekEl.addEventListener("blur", endDrag);
  seekEl.addEventListener("touchcancel", endDrag);

  function pollNow() {
    clearTimeout(nowTimer);
    if (PR.view !== "control" || PR.conn.state() !== "online" || document.hidden) return;
    PR.conn.api("/nowplaying").then(function (n) {
      var view = {}, k;
      for (k in n) if (k !== "timeline") view[k] = n[k];  // a posição muda a cada consulta: não refaz o resto da tela
      var key = JSON.stringify(view);
      if (key !== lastNow) { lastNow = key; renderNow(n); }
      syncTimeline(n);
    }, function () {}).then(function () { nowTimer = setTimeout(pollNow, 3000); });
  }
  PR.on("view", function () { pollNow(); seekLoop(); });
  PR.on("state", function () { pollNow(); seekLoop(); });
  document.addEventListener("visibilitychange", function () { pollNow(); seekLoop(); });
  PR.$$("[data-media]").forEach(function (b) { b.addEventListener("click", function () { setTimeout(pollNow, 500); }); });

  PR.on("status", function (s) {
    var hasAudio = s.volume != null;
    $("#vol-card").hidden = !hasAudio;
    $("#vol-off").hidden = hasAudio;
    if (hasAudio) { vol.sync(s.volume); setMuted(!!s.muted); }
    var hasBri = s.brightness != null;
    $("#bri-card").hidden = !hasBri;  // sem suporte no hardware: o controle nem aparece
    if (hasBri) bri.sync(s.brightness);
  });
})();
