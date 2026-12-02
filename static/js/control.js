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
  var nowTimer, lastNow = "", coverId = "", coverUrl = "", coverSeq = 0;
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
  function renderNow(n) {
    var card = $("#now");
    if (!n.supported) { card.hidden = true; setCover(""); setPlay("unknown"); return; }
    card.hidden = false;
    setCover(n.available ? n.cover : "");
    card.classList.toggle("idle", !n.available);
    $("#now-title").textContent = n.available ? (n.title || n.app || "Reproduzindo") : "Nada tocando";
    $("#now-sub").textContent = n.available ? [n.artist, n.app].filter(Boolean).join(" · ") : "Abra um player no notebook";
    setPlay(n.available ? n.status : "unknown");
  }
  function pollNow() {
    clearTimeout(nowTimer);
    if (PR.view !== "control" || PR.conn.state() !== "online" || document.hidden) return;
    PR.conn.api("/nowplaying").then(function (n) {
      var key = JSON.stringify(n);
      if (key !== lastNow) { lastNow = key; renderNow(n); }
    }, function () {}).then(function () { nowTimer = setTimeout(pollNow, 3000); });
  }
  PR.on("view", pollNow);
  PR.on("state", pollNow);
  document.addEventListener("visibilitychange", pollNow);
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
