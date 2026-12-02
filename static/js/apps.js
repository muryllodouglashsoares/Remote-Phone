/* Aba Apps: todos os aplicativos do notebook de uma vez (toque = abrir), com busca.
   A lista vem do notebook (menu Iniciar + ferramentas básicas + extras do config.json); nada a cadastrar. */
(function () {
  "use strict";
  var PR = window.PR, $ = PR.$, T = PR.tiles;
  var apps = [], query = "", loaded = false, failed = false, shown = "";
  var tiles = $("#tiles"), search = $("#apps-search"), view = $("#view-apps");

  function plain(s) {  // busca sem diferenciar caixa nem acentos ("calculadora" acha "Calculadora", "camera" acha "Câmera")
    s = String(s).toLowerCase();
    return s.normalize ? s.normalize("NFD").replace(/[̀-ͯ]/g, "") : s;
  }
  function matches() {
    var q = plain(query.trim());
    return q ? apps.filter(function (a) { return plain(a.name).indexOf(q) >= 0; }) : apps;
  }

  function render() {
    var list = matches();
    $("#apps-loading").hidden = loaded || failed;
    $("#apps-error").hidden = loaded || !failed;
    $("#apps-bar").hidden = !loaded;
    tiles.hidden = !loaded || !list.length;
    var empty = $("#apps-empty");
    empty.hidden = !loaded || list.length > 0;
    empty.textContent = apps.length ? "Nenhum app encontrado." : "Nenhum app encontrado neste notebook.";
    var count = $("#apps-count");
    count.hidden = !loaded || !apps.length;
    count.textContent = query.trim() ? list.length + " de " + apps.length : apps.length + " apps";
    var key = JSON.stringify([query.trim(), list.map(function (a) { return a.id; })]);
    if (key !== shown) {  // só reconstrói quando algo mudou: voltar à aba não pisca nem refaz os ícones
      shown = key;
      tiles.innerHTML = list.map(function (a) { return T.html("a", a); }).join("");
      T.mount(tiles, view);
    }
  }

  function reload() {
    return PR.conn.api("/apps").then(function (l) { loaded = true; failed = false; apps = l; render(); },
      function (e) { if (!loaded) { failed = true; render(); } else PR.fail(e); });
  }

  T.onPress(tiles, "/apps/");
  search.addEventListener("input", function () { query = search.value; render(); });
  $("#apps-retry").addEventListener("click", function () { failed = false; render(); reload(); });

  PR.on("state", function (st) {
    tiles.classList.toggle("is-offline", st === "offline");
    if (st !== "online") return;
    if (!loaded) reload(); else T.mount(tiles, view);  // ao reconectar, retoma ícones que falharam
  });
  PR.on("view", function (v) { if (v === "apps" && PR.conn.state() === "online") reload(); });
})();
