/* Blocos de app (toque = abre no notebook): ícone real carregado sob demanda ou glifo genérico.
   Compartilhado pelos atalhos fixos (aba Controle) e pela matriz de apps. O alvo de cada item nunca passa pelo
   celular: o painel só conhece id, nome e o tipo do glifo genérico. */
(function () {
  "use strict";
  var PR = window.PR;
  var ROUTES = { a: "/apps/", s: "/shortcuts/" };  // prefixo da chave ("a:<id>", "s:<id>") -> rota da API
  var icons = {};  // chave -> url do ícone real | "none" | "loading"
  var MAX_PARALLEL = 4, waiting = [], busy = 0, waiters = {};  // waiters: quem aguarda o logo de uma chave (ver icon())

  function esc(s) { return String(s).replace(/[&<>"']/g, function (c) { return "&#" + c.charCodeAt(0) + ";"; }); }
  function glyph(kind) { return PR.icon(/^[a-z-]+$/.test(kind || "") ? kind : "app-window"); }
  function isReal(k) { return !!icons[k] && icons[k] !== "none" && icons[k] !== "loading"; }
  function realImg(k) { return '<img alt="" decoding="async" src="' + icons[k] + '">'; }
  function pathOf(k) { return ROUTES[k.charAt(0)] + encodeURIComponent(k.slice(2)) + "/icon"; }

  /* it: { id, name, kind, available? } ; prefix: "a" (app) | "s" (atalho fixo) */
  function html(prefix, it) {
    var k = prefix + ":" + it.id;
    return '<button class="tile' + (it.available === false ? " off" : "") + '" type="button" data-id="' + esc(it.id) + '">' +
      '<span class="tile-ic ' + (isReal(k) ? "real" : "generic") + '" data-icon="' + esc(k) + '">' + (isReal(k) ? realImg(k) : glyph(it.kind)) + "</span>" +
      '<span class="tile-name">' + esc(it.name) + "</span></button>";
  }

  function paint(k) {
    if (!isReal(k)) return;
    PR.$$('[data-icon="' + k + '"]').forEach(function (box) { box.className = "tile-ic real"; box.innerHTML = realImg(k); });
  }
  function load(k) {
    if (icons[k]) return;
    icons[k] = "loading"; waiting.push(k); pump();
  }
  function pump() {  // no máximo MAX_PARALLEL downloads: rápido sem sufocar o notebook nem o celular
    while (busy < MAX_PARALLEL && waiting.length) {
      (function (k) {
        busy++;
        PR.conn.api(pathOf(k)).then(function (blob) { icons[k] = URL.createObjectURL(blob); }, function (e) {
          if (e && e.status === 404) icons[k] = "none";  // sem ícone real: fica o glifo genérico
          else delete icons[k];                          // falha de rede: tenta de novo no próximo mount()
        }).then(function () { busy--; paint(k); flush(k); pump(); });
      })(waiting.shift());
    }
  }

  function flush(k) {
    var list = waiters[k]; delete waiters[k];
    (list || []).forEach(function (cb) { try { cb(isReal(k) ? icons[k] : null); } catch (e) { console.error(e); } });
  }
  /* Logo de UM app fora da grade (ex.: o app que está tocando): cb(url) ou cb(null) se não há logo.
     Usa o mesmo cache dos blocos: nada é baixado duas vezes. prefix: "a" (app) | "s" (atalho fixo). */
  function icon(prefix, id, cb) {
    var k = prefix + ":" + id;
    if (isReal(k)) { cb(icons[k]); return; }
    if (icons[k] === "none") { cb(null); return; }
    (waiters[k] = waiters[k] || []).push(cb);
    load(k);
  }

  /* Pede os ícones só dos blocos que aparecem na tela (a lista de apps pode ter centenas de itens).
     root = elemento rolável que contém o container. Pode ser chamado de novo para retomar ícones que falharam. */
  function mount(container, root) {
    var boxes = PR.$$("[data-icon]", container);
    if (container._io) container._io.disconnect();
    if (!window.IntersectionObserver) { boxes.forEach(function (b) { load(b.getAttribute("data-icon")); }); return; }
    var io = container._io = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) {
        if (!en.isIntersecting) return;
        io.unobserve(en.target); load(en.target.getAttribute("data-icon"));
      });
    }, { root: root || null, rootMargin: "240px 0px" });
    boxes.forEach(function (b) { io.observe(b); });
  }

  /* Toque = abre/ativa no notebook, sem tela intermediária. onOk(id) só roda quando o notebook confirmou a abertura. */
  function press(tile, path, onOk) {
    if (tile.classList.contains("busy")) return;
    PR.buzz(14); tile.classList.add("ok", "busy");
    PR.conn.api(path, "POST").then(function () {
      try { if (onOk) onOk(tile.getAttribute("data-id")); } catch (e) { console.error(e); }
    }, function (e) { tile.classList.remove("ok"); PR.fail(e); }).then(function () {
      tile.classList.remove("busy");
      setTimeout(function () { tile.classList.remove("ok"); }, 700);
    });
  }

  /* Um único ouvinte de clique por container. */
  function onPress(container, route, onOk) {
    container.addEventListener("click", function (ev) {
      var tile = ev.target.closest ? ev.target.closest(".tile") : null;
      if (tile) press(tile, route + encodeURIComponent(tile.getAttribute("data-id")) + "/launch", onOk);
    });
  }

  PR.tiles = { esc: esc, html: html, mount: mount, onPress: onPress, icon: icon };
})();
