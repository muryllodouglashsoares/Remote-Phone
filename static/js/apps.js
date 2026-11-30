/* Área Apps: abrir, adicionar (por catálogo), renomear, reordenar e remover. O alvo nunca passa pelo celular. */
(function () {
  "use strict";
  var PR = window.PR, $ = PR.$;
  var apps = [], editing = false, loaded = false;
  var icons = {};            // id -> url do ícone | "none"
  var queue = Promise.resolve();

  function esc(s) { return String(s).replace(/[&<>"']/g, function (c) { return "&#" + c.charCodeAt(0) + ";"; }); }
  function iconBox(a) { return '<span class="tile-ic" data-icon="' + a.id + '"><b>' + esc(a.name.charAt(0).toUpperCase()) + "</b></span>"; }

  // Ícones reais do executável, um por vez (hardware limitado), com letra como alternativa.
  function loadIcon(id) {
    if (icons[id] === "none") return;
    queue = queue.then(function () {
      if (icons[id]) return icons[id];
      return PR.conn.api("/apps/" + id + "/icon").then(function (blob) { icons[id] = URL.createObjectURL(blob); }, function () { icons[id] = "none"; });
    }).then(function () { paintIcon(id); });
  }
  function paintIcon(id) {
    if (!icons[id] || icons[id] === "none") return;
    PR.$$('[data-icon="' + id + '"]').forEach(function (box) { box.innerHTML = '<img alt="" src="' + icons[id] + '">'; });
  }

  // ---------- ambientes ----------
  var envs = [];
  function loadEnvs() { return PR.conn.api("/environments").then(function (l) { envs = l; renderEnvs(); }, PR.fail); }
  function renderEnvs() {
    $("#envs-box").hidden = !envs.length;
    var chips = $("#envs"), rows = $("#env-rows");
    chips.hidden = editing; rows.hidden = !editing; chips.innerHTML = ""; rows.innerHTML = "";
    envs.forEach(function (e) {
      if (!editing) {
        var c = document.createElement("button");
        c.className = "chip"; c.type = "button"; c.setAttribute("aria-pressed", "false");
        c.innerHTML = PR.icon("layers") + esc(e.name);
        c.addEventListener("click", function () { activate(e, c); });
        chips.appendChild(c);
      } else {
        var li = document.createElement("li");
        li.innerHTML = '<span class="tile-ic">' + PR.icon("layers") + '</span><input maxlength="40" aria-label="Nome do ambiente" value="' + esc(e.name) +
          '"><button class="chip" type="button">Apps (' + e.apps.length + ")</button>";
        $("input", li).addEventListener("change", function (ev) {
          var name = ev.target.value.trim();
          if (!name || name === e.name) { ev.target.value = e.name; return; }
          PR.conn.api("/environments/" + e.id, "PUT", { name: name }).then(function (l) { envs = l; PR.toast("Nome alterado."); }, function (er) { PR.fail(er); loadEnvs(); });
        });
        $(".chip", li).addEventListener("click", function () { openEnvSheet(e); });
        rows.appendChild(li);
      }
    });
  }
  function activate(e, btn) {
    PR.buzz(16); btn.setAttribute("aria-pressed", "true");
    PR.conn.api("/environments/" + e.id + "/activate", "POST").then(function (r) {
      if (r.failed.length) PR.toast("Não foi possível abrir: " + r.failed.join(", "), "error");
      else if (!r.launched.length && !r.skipped.length) PR.toast("Ambiente vazio. Toque em Editar para escolher os apps.");
      else PR.toast(e.name + ": " + r.launched.length + " aberto(s)" + (r.skipped.length ? ", " + r.skipped.length + " já aberto(s)" : ""));
    }, PR.fail).then(function () { setTimeout(function () { btn.setAttribute("aria-pressed", "false"); }, 700); });
  }

  var envSheet = $("#env-sheet"), editingEnv = null, picked = {};
  function renderEnvList() {
    var list = $("#env-list"); list.innerHTML = "";
    apps.forEach(function (a) {
      var li = document.createElement("li");
      li.setAttribute("role", "checkbox"); li.setAttribute("aria-checked", picked[a.id] ? "true" : "false"); li.tabIndex = 0;
      li.innerHTML = iconBox(a) + '<span class="nm">' + esc(a.name) + '</span><span class="tag">' + (picked[a.id] ? "Incluído" : "") + "</span>";
      function toggle() { picked[a.id] = !picked[a.id]; renderEnvList(); }
      li.addEventListener("click", toggle);
      li.addEventListener("keydown", function (ev) { if (ev.key === " " || ev.key === "Enter") { ev.preventDefault(); toggle(); } });
      list.appendChild(li); paintIcon(a.id);
    });
  }
  function openEnvSheet(e) {
    editingEnv = e; picked = {}; e.apps.forEach(function (id) { picked[id] = true; });
    $("#env-title").textContent = "Apps de " + e.name; renderEnvList(); envSheet.hidden = false;
  }
  function closeEnvSheet() { envSheet.hidden = true; }
  $("#env-save").addEventListener("click", function () {
    var ids = apps.filter(function (a) { return picked[a.id]; }).map(function (a) { return a.id; });
    PR.conn.api("/environments/" + editingEnv.id, "PUT", { apps: ids }).then(function (l) { envs = l; closeEnvSheet(); renderEnvs(); PR.toast("Ambiente salvo."); }, PR.fail);
  });
  PR.$$("[data-close]", envSheet).forEach(function (el) { el.addEventListener("click", closeEnvSheet); });

  function render() {
    renderEnvs();
    var tiles = $("#tiles"), rows = $("#rows");
    $("#apps-empty").hidden = apps.length > 0 || !loaded;
    $("#apps-empty").textContent = editing ? "Nenhum app na lista. Toque em Adicionar app." :
      "Nenhum app na lista. Toque em Editar e depois em Adicionar app.";
    tiles.hidden = editing; rows.hidden = !editing; $("#add-app").hidden = !editing;
    $("#edit-toggle").textContent = editing ? "Concluir" : "Editar";
    $("#edit-toggle").setAttribute("aria-pressed", editing ? "true" : "false");
    tiles.innerHTML = ""; rows.innerHTML = "";
    apps.forEach(function (a, i) {
      if (!editing) {
        var t = document.createElement("button");
        t.className = "tile"; t.type = "button"; t.setAttribute("data-id", a.id);
        t.innerHTML = iconBox(a) + '<span class="tile-name">' + esc(a.name) + "</span>";
        t.addEventListener("click", function () { launch(a, t); });
        tiles.appendChild(t);
      } else {
        var li = document.createElement("li");
        li.innerHTML = iconBox(a) + '<input maxlength="40" aria-label="Nome do app" value="' + esc(a.name) + '">' +
          '<button class="icon-btn up" aria-label="Mover para cima"' + (i === 0 ? " disabled" : "") + ">" + PR.icon("chevron-up") + "</button>" +
          '<button class="icon-btn down" aria-label="Mover para baixo"' + (i === apps.length - 1 ? " disabled" : "") + ">" + PR.icon("chevron-down") + "</button>" +
          '<button class="icon-btn del" aria-label="Remover ' + esc(a.name) + '">' + PR.icon("trash-2") + "</button>";
        bindRow(li, a, i);
        rows.appendChild(li);
      }
      loadIcon(a.id); paintIcon(a.id);
    });
  }

  function launch(a, tile) {
    PR.buzz(14); tile.classList.add("ok");
    PR.conn.api("/apps/" + a.id + "/launch", "POST").then(null, PR.fail).then(function () {
      setTimeout(function () { tile.classList.remove("ok"); }, 800);
    });
  }

  function apply(list) { apps = list; render(); }
  function reload() { return PR.conn.api("/apps").then(function (l) { loaded = true; apply(l); loadEnvs(); }, PR.fail); }

  function bindRow(li, a, i) {
    var input = $("input", li);
    input.addEventListener("change", function () {
      var name = input.value.trim();
      if (!name || name === a.name) { input.value = a.name; return; }
      PR.conn.api("/apps/" + a.id, "PATCH", { name: name }).then(function (l) { apps = l; PR.toast("Nome alterado."); }, function (e) { PR.fail(e); reload(); });
    });
    $(".up", li).addEventListener("click", function () { move(i, -1); });
    $(".down", li).addEventListener("click", function () { move(i, 1); });
    var del = $(".del", li), t;
    del.addEventListener("click", function () {
      if (!del.classList.contains("confirm")) {  // dois toques: evita remover sem querer
        del.classList.add("confirm"); del.setAttribute("aria-label", "Confirmar remoção de " + a.name);
        PR.toast("Toque de novo para remover \u201c" + a.name + "\u201d.");
        clearTimeout(t); t = setTimeout(function () { del.classList.remove("confirm"); }, 3000);
        return;
      }
      PR.conn.api("/apps/" + a.id, "DELETE").then(function (l) { apply(l); loadEnvs(); }, function (e) { PR.fail(e); reload(); });
    });
  }

  function move(i, d) {
    var j = i + d;
    if (j < 0 || j >= apps.length) return;
    var copy = apps.slice(), tmp = copy[i]; copy[i] = copy[j]; copy[j] = tmp;
    apply(copy);  // otimista
    PR.conn.api("/apps/order", "PUT", { ids: copy.map(function (x) { return x.id; }) }).then(null, function (e) { PR.fail(e); reload(); });
  }

  $("#edit-toggle").addEventListener("click", function () { editing = !editing; render(); });

  // ---------- adicionar (catálogo) ----------
  var catalog = [], sheet = $("#sheet");
  function renderCatalog() {
    var q = $("#sheet-search").value.trim().toLowerCase(), list = $("#sheet-list");
    list.innerHTML = "";
    var shown = catalog.filter(function (c) { return !q || c.name.toLowerCase().indexOf(q) >= 0; });
    if (!shown.length) { list.innerHTML = '<li aria-disabled="true"><span></span><span class="nm">Nenhum app encontrado.</span><span></span></li>'; return; }
    shown.forEach(function (c) {
      var li = document.createElement("li");
      li.innerHTML = '<span class="tile-ic"><b>' + esc(c.name.charAt(0).toUpperCase()) + '</b></span><span class="nm">' + esc(c.name) +
        '</span><span class="tag">' + (c.added ? "Na lista" : "") + "</span>";
      if (c.added) li.setAttribute("aria-disabled", "true");
      else li.addEventListener("click", function () {
        PR.conn.api("/apps", "POST", { key: c.key }).then(function (l) { closeSheet(); apply(l); PR.toast("App adicionado."); }, PR.fail);
      });
      list.appendChild(li);
    });
  }
  function openSheet() {
    sheet.hidden = false; $("#sheet-search").value = ""; $("#sheet-list").innerHTML = '<li aria-disabled="true"><span></span><span class="nm">Carregando…</span><span></span></li>';
    PR.conn.api("/apps/catalog").then(function (c) { catalog = c; renderCatalog(); }, function (e) { closeSheet(); PR.fail(e); });
  }
  function closeSheet() { sheet.hidden = true; }
  $("#add-app").addEventListener("click", openSheet);
  $("#sheet-search").addEventListener("input", renderCatalog);
  PR.$$("[data-close]", sheet).forEach(function (el) { el.addEventListener("click", closeSheet); });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape") { if (!sheet.hidden) closeSheet(); if (!envSheet.hidden) closeEnvSheet(); } });

  PR.on("state", function (st) { if (st === "online" && !loaded) reload(); });
  PR.on("view", function (v) { if (v === "apps" && PR.conn.state() === "online") reload(); else if (v !== "apps" && editing) { editing = false; render(); } });
})();
