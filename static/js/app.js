/* Núcleo do painel: utilitários, eventos, navegação, cabeçalho e estado da conexão. */
(function (global) {
  "use strict";
  var PR = global.PR = global.PR || {};
  var $ = function (s, root) { return (root || document).querySelector(s); };
  PR.$ = $;
  PR.$$ = function (s, root) { return Array.prototype.slice.call((root || document).querySelectorAll(s)); };

  var handlers = {};
  PR.on = function (name, fn) { (handlers[name] = handlers[name] || []).push(fn); };
  PR.emit = function (name, data) {
    (handlers[name] || []).forEach(function (fn) { try { fn(data); } catch (e) { console.error(e); } });
  };

  PR.buzz = function (ms) { try { if (navigator.vibrate) navigator.vibrate(ms || 8); } catch (e) {} };
  PR.icon = function (name, cls) {
    return '<svg class="ic ' + (cls || "") + '" aria-hidden="true"><use href="/icons.svg#i-' + name + '"/></svg>';
  };
  PR.store = {
    get: function (k) { try { return localStorage.getItem(k) || ""; } catch (e) { return ""; } },
    set: function (k, v) { try { localStorage.setItem(k, v); } catch (e) {} }
  };

  var toastTimer;
  PR.toast = function (msg, kind) {
    var el = $("#toast");
    el.textContent = msg; el.className = "toast" + (kind === "error" ? " error" : ""); el.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { el.hidden = true; }, kind === "error" ? 4500 : 2500);
  };
  PR.fail = function (e) {
    if (e && e.status === 401) return;  // a sobreposição de "não pareado" já explica
    PR.toast((e && e.message) || "Erro inesperado.", "error");
  };

  // ---------- navegação ----------
  var VIEWS = ["control", "apps", "desk"];
  PR.view = "control";
  PR.showView = function (name) {
    if (VIEWS.indexOf(name) < 0) name = "control";
    PR.view = name;
    VIEWS.forEach(function (v) {
      $("#view-" + v).hidden = v !== name;
      $("#tab-" + v).setAttribute("aria-selected", v === name ? "true" : "false");
    });
    PR.store.set("pr_view", name);
    if (global.PR.conn) PR.conn.setSlow(name === "desk");
    PR.emit("view", name);
  };
  PR.$$(".tab").forEach(function (tab) {
    tab.addEventListener("click", function () { PR.buzz(6); PR.showView(tab.getAttribute("data-view")); });
  });

  // ---------- cabeçalho e conexão ----------
  var STATE_TEXT = { online: "Conectado", connecting: "Conectando", offline: "Sem conexão", unpaired: "Não pareado" };
  PR.on("state", function (st) {
    $("#dot").classList.toggle("on", st === "online");
    $("#conn-text").textContent = STATE_TEXT[st] || "";
    $("#unpaired").hidden = st !== "unpaired";
    var banner = $("#banner");
    banner.hidden = st !== "offline";
    banner.textContent = "Sem conexão com o notebook. Reconectando…";
  });
  PR.on("status", function (s) {
    $("#host").textContent = s.host || "Notebook";
    var b = $("#battery");
    b.hidden = s.battery == null;
    if (s.battery != null) {
      b.innerHTML = PR.icon(s.charging ? "battery-charging" : "battery") + s.battery + "%";
      b.setAttribute("aria-label", "Bateria do notebook " + s.battery + "%" + (s.charging ? ", carregando" : ""));
    }
  });
})(window);
