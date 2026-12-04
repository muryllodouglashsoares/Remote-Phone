/* Aba Apps: todos os aplicativos do notebook de uma vez (toque = abrir), ordenados pelo uso.
   A lista vem do notebook (menu Iniciar + ferramentas básicas + extras do config.json); nada a cadastrar.
   "Mais utilizados" vem do histórico guardado neste celular (localStorage), contado só quando o app abriu de fato. */
(function () {
  "use strict";
  var PR = window.PR, $ = PR.$, T = PR.tiles, U = PR.usage;
  var apps = [], counts = U.parse(PR.store.get(U.KEY)), loaded = false, failed = false, shown = "", reorder;
  var tiles = $("#tiles"), tilesTop = $("#tiles-top"), view = $("#view-apps");

  function render() {
    var parts = U.split(apps, counts), hasTop = parts.top.length > 0;
    $("#apps-loading").hidden = loaded || failed;
    $("#apps-error").hidden = loaded || !failed;
    $("#apps-bar").hidden = !loaded;
    $("#apps-top-sec").hidden = !loaded || !hasTop;
    $("#apps-rest-sec").hidden = !loaded || !parts.rest.length;
    $("#apps-rest-title").hidden = !hasTop;  // "Todos os apps" só faz sentido abaixo de "Mais utilizados"
    var empty = $("#apps-empty");
    empty.hidden = !loaded || apps.length > 0;
    empty.textContent = "Nenhum app encontrado neste notebook.";
    var count = $("#apps-count");
    count.hidden = !loaded || !apps.length;
    count.textContent = apps.length + " apps";
    var key = JSON.stringify([parts.top.map(function (a) { return a.id; }), parts.rest.map(function (a) { return a.id; })]);
    if (key !== shown) {  // só reconstrói quando algo mudou: voltar à aba não pisca nem refaz os ícones
      shown = key;
      tilesTop.innerHTML = parts.top.map(function (a) { return T.html("a", a); }).join("");
      tiles.innerHTML = parts.rest.map(function (a) { return T.html("a", a); }).join("");
      T.mount(tilesTop, view); T.mount(tiles, view);
    }
  }

  function reload() {
    return PR.conn.api("/apps").then(function (l) { loaded = true; failed = false; apps = l; render(); },
      function (e) { if (!loaded) { failed = true; render(); } else PR.fail(e); });
  }

  /* O notebook confirmou a abertura: soma 1 ao app e o reposiciona. A lista só é reordenada depois do feedback
     do toque (o bloco não some debaixo do dedo). */
  function used(id) {
    counts = U.record(counts, id);
    PR.store.set(U.KEY, JSON.stringify(counts));
    clearTimeout(reorder);
    reorder = setTimeout(render, 900);
  }

  T.onPress(tiles, "/apps/", used);
  T.onPress(tilesTop, "/apps/", used);
  $("#apps-retry").addEventListener("click", function () { failed = false; render(); reload(); });

  PR.on("state", function (st) {
    tiles.classList.toggle("is-offline", st === "offline");
    tilesTop.classList.toggle("is-offline", st === "offline");
    if (st !== "online") return;
    if (!loaded) reload(); else { T.mount(tilesTop, view); T.mount(tiles, view); }  // ao reconectar, retoma ícones que falharam
  });
  PR.on("view", function (v) { if (v === "apps" && PR.conn.state() === "online") reload(); });
})();
