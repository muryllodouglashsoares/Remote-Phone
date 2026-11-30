/* Conexão com o agente: pareamento (token), chamadas autenticadas, reconexão e endereço alternativo.
   Compatível com Chrome/Android antigo: sem ?., ??, AbortController ou catch sem parâmetro. */
(function (global) {
  "use strict";
  var KEY_TOKEN = "pr_token", KEY_ALT = "pr_alt";
  var OK_DELAY = 2500, BACKOFF = [2500, 5000, 10000, 15000], TIMEOUT = 5000, PROBE_AFTER = 3;

  function store(key, value) {
    try { if (value === null) localStorage.removeItem(key); else localStorage.setItem(key, value); } catch (e) {}
  }
  function load(key) { try { return localStorage.getItem(key) || ""; } catch (e) { return ""; } }

  // Só origens da rede local podem receber o token (evita vazar para um endereço forjado).
  function isLanOrigin(origin) {
    var m = /^http:\/\/([A-Za-z0-9.-]+)(?::(\d{1,5}))?$/.exec(origin || "");
    if (!m) return false;
    var h = m[1].toLowerCase();
    if (/\.local$/.test(h)) return true;
    var p = /^(\d+)\.(\d+)\.(\d+)\.(\d+)$/.exec(h);
    if (!p) return false;
    var a = +p[1], b = +p[2];
    return a === 10 || (a === 172 && b >= 16 && b <= 31) || (a === 192 && b === 168) || (a === 169 && b === 254) || a === 127;
  }

  var token = "", alt = "", view = "";
  function intake() {
    var hash = new URLSearchParams(location.hash.replace(/^#/, ""));
    var incoming = hash.get("t") || new URLSearchParams(location.search).get("token");
    if (incoming) {
      store(KEY_TOKEN, incoming);
      var a = hash.get("alt");
      store(KEY_ALT, a && isLanOrigin(a) ? a : null);  // alt só acompanha um token novo
    }
    view = hash.get("v") || "";
    if (incoming || location.hash || location.search) history.replaceState(null, "", location.pathname);
    token = load(KEY_TOKEN);
    alt = load(KEY_ALT);
  }
  intake();

  var listeners = { status: function () {}, state: function () {} };
  var state = token ? "connecting" : "unpaired";
  var fails = 0, timer = null, running = false, slow = false;

  function setState(s) { if (s !== state) { state = s; listeners.state(s); } }

  function withTimeout(promise) {
    return new Promise(function (resolve, reject) {
      var t = setTimeout(function () { reject(makeError("timeout", 0, true)); }, TIMEOUT);
      promise.then(function (v) { clearTimeout(t); resolve(v); }, function (e) { clearTimeout(t); reject(e); });
    });
  }
  function makeError(message, status, offline) {
    var e = new Error(message); e.status = status; e.offline = !!offline; return e;
  }

  function api(path, method, body) {
    if (!token) return Promise.reject(makeError("Celular não pareado.", 401));
    return withTimeout(fetch("/api" + path, {
      method: method || "GET",
      headers: { "X-Token": token, "Content-Type": "application/json" },
      body: body ? JSON.stringify(body) : undefined
    })).catch(function (e) {
      throw e.offline ? e : makeError("Sem conexão com o notebook.", 0, true);
    }).then(function (res) {
      if (res.status === 401) { unpair(); throw makeError("Celular não pareado.", 401); }
      if (!res.ok) {
        return res.json().catch(function () { return {}; }).then(function (j) {
          throw makeError(j.detail || "Erro inesperado.", res.status);
        });
      }
      var type = res.headers.get("content-type") || "";
      return type.indexOf("application/json") === 0 ? res.json() : res.blob();
    });
  }

  function unpair() {
    store(KEY_TOKEN, null); store(KEY_ALT, null); token = ""; alt = "";
    stop(); setState("unpaired");
  }

  // O IP mudou? Se o endereço alternativo (nome .local ou IP) responder, muda para ele levando o token.
  function probeAlt() {
    if (!alt || !isLanOrigin(alt) || alt === location.origin) return Promise.resolve(false);
    return withTimeout(fetch(alt + "/api/ping", { mode: "no-cors", cache: "no-store" })).then(function () {
      location.replace(alt + "/#t=" + encodeURIComponent(token) + "&alt=" + encodeURIComponent(location.origin));
      return true;
    }, function () { return false; });
  }

  function schedule(delay) { clearTimeout(timer); if (running && !document.hidden) timer = setTimeout(poll, delay); }

  function poll() {
    clearTimeout(timer);
    api("/status").then(function (data) {
      fails = 0; setState("online"); listeners.status(data); schedule(slow ? 10000 : OK_DELAY);
    }, function (e) {
      if (e.status === 401 || !running) return;
      if (!e.offline) { fails = 0; setState("online"); schedule(OK_DELAY); return; }  // agente respondeu com erro
      fails++; setState("offline");
      var next = BACKOFF[Math.min(fails - 1, BACKOFF.length - 1)];
      if (fails >= PROBE_AFTER) { probeAlt().then(function (moved) { if (!moved) schedule(next); }); }
      else schedule(next);
    });
  }

  function stop() { running = false; clearTimeout(timer); }
  function start(opts) {
    if (opts) { listeners.status = opts.onStatus || listeners.status; listeners.state = opts.onState || listeners.state; }
    listeners.state(state);
    if (!token) return;
    running = true; fails = 0; poll();
  }
  function wake() { if (running) { fails = 0; poll(); } }
  document.addEventListener("visibilitychange", function () { if (document.hidden) clearTimeout(timer); else wake(); });
  global.addEventListener("online", wake);
  global.addEventListener("pageshow", wake);

  global.PR = global.PR || {};
  global.PR.conn = {
    api: api, start: start, stop: stop, wake: wake, unpair: unpair,
    hasToken: function () { return !!token; },
    state: function () { return state; },
    view: function () { return view; },
    setSlow: function (v) { slow = !!v; },
    isLanOrigin: isLanOrigin
  };
})(window);
