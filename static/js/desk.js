/* Modo mesa: relógio, estado do notebook e Pomodoro. Roda inteiro no celular (sem requisições extras). */
(function () {
  "use strict";
  var PR = window.PR, $ = PR.$, P = PR.pomo;
  var DAYS = ["domingo", "segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado"];
  var MONTHS = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"];
  var C = 2 * Math.PI * 88;
  var KEY = "pr_pomo", KEY_SOUND = "pr_pomo_sound";

  $("#desk").innerHTML =
    '<div class="desk-grid">' +
    '<section class="clock-box" aria-label="Relógio"><div class="clock" id="desk-clock">--:--</div><div class="date" id="date"></div>' +
    '<div class="desk-status"><span class="dot" id="desk-dot"></span><span id="desk-conn">Conectando…</span><span id="desk-bat"></span></div></section>' +
    '<section class="card pomo" id="pomo" aria-label="Pomodoro">' +
    '<div class="pomo-phase" id="pomo-phase">Foco</div>' +
    '<div class="ring"><svg viewBox="0 0 200 200" aria-hidden="true"><circle class="ring-bg" cx="100" cy="100" r="88"/>' +
    '<circle class="ring-fg" id="ring-fg" cx="100" cy="100" r="88" stroke-dasharray="' + C.toFixed(1) + '" stroke-dashoffset="' + C.toFixed(1) + '"/></svg>' +
    '<div class="pomo-time" id="pomo-time" role="timer">25:00</div></div>' +
    '<div class="pomo-ctrl"><button class="icon-btn" id="pomo-reset" aria-label="Reiniciar Pomodoro">' + PR.icon("rotate-ccw") + "</button>" +
    '<button class="btn play" id="pomo-toggle" aria-label="Iniciar">' + PR.icon("play", "fill") + "</button>" +
    '<button class="icon-btn" id="pomo-skip" aria-label="Pular fase">' + PR.icon("skip-forward") + "</button></div>" +
    '<div class="pomo-opts" id="pomo-presets" role="group" aria-label="Duração"></div>' +
    '<div class="pomo-foot"><span id="pomo-count">Ciclos: 0</span>' +
    '<button class="icon-btn" id="pomo-sound" aria-pressed="true" aria-label="Som ao terminar">' + PR.icon("bell") + "</button></div>" +
    "</section></div>";

  // ---------- relógio (local, 1x por segundo, só com a área visível) ----------
  function pad(n) { return (n < 10 ? "0" : "") + n; }
  function paintClock() {
    var d = new Date();
    $("#desk-clock").textContent = pad(d.getHours()) + ":" + pad(d.getMinutes());
    $("#date").textContent = DAYS[d.getDay()] + ", " + d.getDate() + " de " + MONTHS[d.getMonth()];
  }
  var clockTimer;
  function clockLoop() {
    clearInterval(clockTimer);
    if (PR.view === "desk" && !document.hidden) { paintClock(); clockTimer = setInterval(paintClock, 1000); }
  }

  // ---------- estado do notebook (vem do mesmo polling da conexão) ----------
  var host = "", conn = "connecting", battery = "";
  var CONN_TEXT = { offline: "Sem conexão", unpaired: "Não pareado", connecting: "Conectando…" };
  function paintStatus() {
    $("#desk-dot").classList.toggle("on", conn === "online");
    $("#desk-conn").textContent = conn === "online" ? "Conectado" + (host ? " a " + host : "") : CONN_TEXT[conn] || "";
    $("#desk-bat").textContent = battery;
  }
  PR.on("status", function (s) {
    host = s.host || host;
    battery = s.battery == null ? "" : " · bateria " + s.battery + "%" + (s.charging ? " (carregando)" : "");
    paintStatus();
  });
  PR.on("state", function (st) { conn = st; paintStatus(); });

  // ---------- Pomodoro ----------
  var state = P.restore(PR.store.get(KEY)) || P.fresh(P.PRESETS[0]);
  var sound = PR.store.get(KEY_SOUND) !== "off", audio = null, timer = null;
  state = P.tick(state, Date.now()).state;  // recarregou depois do fim? aplica uma vez

  function save() { PR.store.set(KEY, P.serialize(state)); }
  function mmss(ms) {
    var t = Math.ceil(ms / 1000), m = Math.floor(t / 60);
    return pad(m) + ":" + pad(t % 60);
  }
  function paintPomo() {
    var now = Date.now(), running = state.status === "running", brk = state.phase === "break";
    $("#pomo-time").textContent = mmss(P.remaining(state, now));
    $("#pomo-phase").textContent = brk ? "Pausa" : "Foco";
    $("#pomo").classList.toggle("is-break", brk);
    $("#ring-fg").setAttribute("stroke-dashoffset", (C * (1 - P.progress(state, now))).toFixed(1));
    var t = $("#pomo-toggle");
    t.innerHTML = PR.icon(running ? "pause" : "play", "fill");
    t.setAttribute("aria-label", running ? "Pausar" : state.status === "paused" ? "Continuar" : "Iniciar");
    $("#pomo-count").textContent = "Ciclos: " + state.cycles;
    PR.$$("#pomo-presets .chip").forEach(function (c, i) {
      c.setAttribute("aria-pressed", P.PRESETS[i].work === state.work && P.PRESETS[i].brk === state.brk ? "true" : "false");
    });
    $("#pomo-sound").setAttribute("aria-pressed", sound ? "true" : "false");
    $("#pomo-sound").innerHTML = PR.icon(sound ? "bell" : "bell-off");
  }

  function beep() {
    if (!sound || !audio) return;
    try {
      [0, 0.25].forEach(function (delay) {
        var o = audio.createOscillator(), g = audio.createGain();
        o.frequency.value = 880; g.gain.value = 0.15;
        o.connect(g); g.connect(audio.destination);
        o.start(audio.currentTime + delay); o.stop(audio.currentTime + delay + 0.15);
      });
    } catch (e) {}
  }
  function notify(finished) {
    var box = $("#pomo"); box.classList.add("flash");
    setTimeout(function () { box.classList.remove("flash"); }, 2500);
    try { if (navigator.vibrate) navigator.vibrate([200, 100, 200]); } catch (e) {}
    beep();
    PR.toast(finished === "work" ? "Foco concluído. Hora da pausa!" : "Pausa terminada. Pronto para o próximo foco?");
  }

  function loop() {
    clearInterval(timer);
    if (state.status !== "running") return;
    timer = setInterval(function () {
      var r = P.tick(state, Date.now());
      state = r.state;
      if (r.finished) { save(); notify(r.finished); if (state.status !== "running") clearInterval(timer); }
      paintPomo();
    }, 250);
  }
  function apply(next) { state = next; save(); paintPomo(); loop(); }

  $("#pomo-toggle").addEventListener("click", function () {
    PR.buzz(12);
    if (!audio) { try { var AC = window.AudioContext || window.webkitAudioContext; if (AC) audio = new AC(); } catch (e) {} }  // exige um toque do usuário
    if (audio && audio.state === "suspended") audio.resume();
    apply(state.status === "running" ? P.pause(state, Date.now()) : P.start(state, Date.now()));
  });
  $("#pomo-reset").addEventListener("click", function () { PR.buzz(8); apply(P.reset(state)); });
  $("#pomo-skip").addEventListener("click", function () { PR.buzz(8); apply(P.skip(state, Date.now())); });
  $("#pomo-sound").addEventListener("click", function () {
    sound = !sound; PR.store.set(KEY_SOUND, sound ? "on" : "off"); paintPomo();
  });
  var presets = $("#pomo-presets");
  P.PRESETS.forEach(function (p) {
    var b = document.createElement("button");
    b.className = "chip"; b.type = "button"; b.textContent = p.work + "/" + p.brk;
    b.setAttribute("aria-label", "Foco de " + p.work + " minutos e pausa de " + p.brk);
    b.addEventListener("click", function () { PR.buzz(8); apply(P.setPreset(p)); });
    presets.appendChild(b);
  });

  PR.on("view", clockLoop);
  document.addEventListener("visibilitychange", function () { clockLoop(); paintPomo(); loop(); });
  paintPomo(); loop(); save();
})();
