/* Modo painel: tela cheia (Fullscreen API) + manter a tela ligada (Wake Lock API) + layout compacto.
   Nada aqui é presumido como suportado: Fullscreen pode faltar (iPhone) e Wake Lock só existe em HTTPS/localhost
   (o painel normalmente roda em http na rede local). Sem suporte, o layout compacto continua funcionando. */
(function (global) {
  "use strict";
  var PR = global.PR = global.PR || {};

  // env: { doc, nav, secure, loadWake(), saveWake(bool), setLayout(bool), onChange(info) } — injetável para testes.
  function create(env) {
    var doc = env.doc, nav = env.nav || {}, sentinel = null, seq = 0;
    var st = { active: false, fullscreen: false, wakeWanted: env.loadWake() !== false, wake: "off" };

    function root() { return doc.documentElement; }
    function fsRequest() { var el = root(); return el.requestFullscreen || el.webkitRequestFullscreen || el.msRequestFullscreen || null; }
    function fsActive() { return !!(doc.fullscreenElement || doc.webkitFullscreenElement); }
    function wakeSupported() { return !!(nav.wakeLock && typeof nav.wakeLock.request === "function"); }
    function info() {
      return { active: st.active, fullscreen: st.fullscreen, fullscreenSupported: !!fsRequest(), wakeSupported: wakeSupported(),
        secure: env.secure !== false, wakeWanted: st.wakeWanted, wake: st.wake };
    }
    function emit() { if (env.onChange) env.onChange(info()); }

    function releaseWake() {
      seq++;
      var s = sentinel; sentinel = null; st.wake = "off";
      if (s && s.release) { try { var p = s.release(); if (p && p.catch) p.catch(function () {}); } catch (e) {} }
    }
    // Pede (ou solta) o bloqueio de tela conforme o modo e a preferência. Nunca lança: falha vira estado.
    function applyWake() {
      if (!st.active || !st.wakeWanted) { releaseWake(); return Promise.resolve(); }
      if (!wakeSupported()) { st.wake = "unsupported"; return Promise.resolve(); }
      if (sentinel) return Promise.resolve();
      var mine = ++seq;
      return Promise.resolve().then(function () { return nav.wakeLock.request("screen"); }).then(function (s) {
        if (mine !== seq || !st.active || !st.wakeWanted) { try { s.release(); } catch (e) {} return; }  // desligado enquanto pedia
        sentinel = s; st.wake = "on";
        if (s.addEventListener) s.addEventListener("release", function () {  // o sistema soltou (aba oculta, economia de energia)
          if (sentinel === s) { sentinel = null; st.wake = "off"; emit(); }
        });
      }, function () { if (mine === seq) st.wake = "denied"; });
    }

    function leaveFullscreen() {
      var exit = doc.exitFullscreen || doc.webkitExitFullscreen || doc.msExitFullscreen;
      if (!exit || !fsActive()) return;
      try { var p = exit.call(doc); if (p && p.catch) p.catch(function () {}); } catch (e) {}
    }

    function enter() {
      if (st.active) return Promise.resolve(info());
      st.active = true; env.setLayout(true); emit();
      var req = fsRequest(), fs = Promise.resolve(false);
      if (req) {
        try { fs = Promise.resolve(req.call(root(), { navigationUI: "hide" })).then(function () { return true; }, function () { return false; }); }
        catch (e) { fs = Promise.resolve(false); }
      }
      return fs.then(function (ok) {
        if (!st.active) { leaveFullscreen(); return info(); }  // o usuário saiu enquanto o navegador decidia
        st.fullscreen = ok;
        return applyWake().then(function () { emit(); return info(); });
      });
    }

    function exit() {
      if (!st.active) return;
      var wasFullscreen = st.fullscreen;
      st.active = false; st.fullscreen = false;
      env.setLayout(false); releaseWake();
      if (wasFullscreen || fsActive()) leaveFullscreen();
      emit();
    }

    function setWake(on) {
      st.wakeWanted = !!on; env.saveWake(st.wakeWanted);
      return applyWake().then(function () { emit(); return info(); });
    }

    return {
      info: info, enter: enter, exit: exit, setWake: setWake,
      toggle: function () { if (st.active) { exit(); return Promise.resolve(info()); } return enter(); },
      // Voltar/gesto do Android sai da tela cheia por conta própria: o modo acompanha.
      onFullscreenChange: function () {
        if (fsActive()) { st.fullscreen = true; return; }
        if (st.fullscreen) { st.fullscreen = false; if (st.active) exit(); }
      },
      // O Wake Lock é liberado quando a página fica oculta; ao voltar, pede de novo.
      onVisibility: function () {
        if (!doc.hidden && st.active && st.wakeWanted && !sentinel) applyWake().then(emit);
      }
    };
  }

  // Texto de ajuda do interruptor "manter a tela ligada", conforme o que o navegador permite.
  function wakeHint(s) {
    if (!s.wakeSupported) {
      return s.secure ? "Este navegador não oferece esse recurso."
        : "Indisponível: o navegador só permite em conexões seguras (HTTPS). Neste endereço (http) use o tempo de tela do Android.";
    }
    if (s.active && s.wakeWanted && s.wake === "denied") return "O sistema recusou agora (economia de bateria?). Tente de novo.";
    return "Vale enquanto a tela cheia estiver ligada.";
  }
  function fullscreenMessage(s) {
    var wake = s.wakeWanted ? (s.wake === "on" ? " A tela ficará ligada." : s.wakeSupported ? "" : " Manter a tela ligada não está disponível aqui.") : "";
    if (s.fullscreen) return "Tela cheia ativa." + wake;
    return "Modo painel ativo. Este navegador não esconde as barras; use o menu do navegador (Adicionar à tela inicial)." + wake;
  }

  PR.kiosk = { create: create, wakeHint: wakeHint, fullscreenMessage: fullscreenMessage };

  if (typeof document === "undefined" || !PR.$) return;
  var $ = PR.$, btn = $("#fs-btn"), optHost = null;
  var ctl = create({
    doc: document, nav: navigator, secure: global.isSecureContext !== false,
    loadWake: function () { return PR.store.get("pr_wake") !== "0"; },
    saveWake: function (on) { PR.store.set("pr_wake", on ? "1" : "0"); },
    setLayout: function (on) { document.documentElement.classList.toggle("kiosk", on); },
    onChange: paint
  });

  function paint(s) {
    btn.setAttribute("aria-pressed", s.active ? "true" : "false");
    btn.setAttribute("aria-label", s.active ? "Sair da tela cheia" : "Tela cheia");
    $("#fs-ic").innerHTML = '<use href="/icons.svg#i-' + (s.active ? "minimize" : "maximize") + '"/>';
    if (optHost && document.body.contains(optHost)) renderOptions(optHost);
  }

  // Interruptor na folha "Sistema".
  function renderOptions(host) {
    optHost = host;
    var s = ctl.info(), on = s.wakeWanted && s.wakeSupported;
    host.innerHTML = '<h3 class="sub opt-title">Este celular</h3>' +
      '<button class="opt" type="button" role="switch" id="opt-wake" aria-checked="' + (on ? "true" : "false") + '"' + (s.wakeSupported ? "" : " disabled") + ">" +
      '<span class="opt-text"><strong>Manter a tela ligada</strong><small>' + wakeHint(s) + '</small></span><span class="switch" aria-hidden="true"></span></button>';
    $("#opt-wake").addEventListener("click", function () { PR.buzz(8); ctl.setWake(!ctl.info().wakeWanted); });
  }
  PR.kioskUI = { render: renderOptions };

  btn.addEventListener("click", function () {
    PR.buzz(10);
    var was = ctl.info().active;
    ctl.toggle().then(function (s) { if (!was && s.active) PR.toast(fullscreenMessage(s)); });
  });
  ["fullscreenchange", "webkitfullscreenchange"].forEach(function (ev) { document.addEventListener(ev, ctl.onFullscreenChange); });
  document.addEventListener("visibilitychange", ctl.onVisibility);
  paint(ctl.info());
})(typeof window !== "undefined" ? window : globalThis);
