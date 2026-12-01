/* Aba Apps: matriz de aplicativos (toque = abrir no notebook), ambientes (discretos, abaixo da matriz) e edição.
   O alvo de cada app nunca passa pelo celular: o painel só conhece id, nome e o tipo do glifo genérico. */
(function () {
  "use strict";
  var PR = window.PR, $ = PR.$;
  var apps = [], envs = [], editing = false, loaded = false, failed = false, shown = "";
  var envsOpen = PR.store.get("pr_envs_open") === "1";
  var tiles = $("#tiles"), rows = $("#rows");

  function esc(s) { return String(s).replace(/[&<>"']/g, function (c) { return "&#" + c.charCodeAt(0) + ";"; }); }
  function glyph(kind) { return PR.icon(/^[a-z-]+$/.test(kind || "") ? kind : "app-window"); }

  // ---------- ícones: reais quando existem; glifo genérico (outline, tracejado) quando não ----------
  var icons = {};  // chave ("a:<id>" app, "c:<key>" catálogo) -> url do ícone real | "none" | "loading"
  var MAX_PARALLEL = 4, waiting = [], busy = 0;

  function isReal(k) { return !!icons[k] && icons[k] !== "none" && icons[k] !== "loading"; }
  function iconBox(k, kind) {
    return '<span class="tile-ic ' + (isReal(k) ? "real" : "generic") + '" data-icon="' + k + '">' +
      (isReal(k) ? '<img alt="" decoding="async" src="' + icons[k] + '">' : glyph(kind)) + "</span>";
  }
  function paintIcon(k) {
    if (!isReal(k)) return;
    PR.$$('[data-icon="' + k + '"]').forEach(function (box) {
      box.className = "tile-ic real"; box.innerHTML = '<img alt="" decoding="async" src="' + icons[k] + '">';
    });
  }
  function loadIcon(k, path) {
    if (icons[k]) return;
    icons[k] = "loading"; waiting.push({ k: k, path: path }); pump();
  }
  function pump() {  // no máximo MAX_PARALLEL downloads: rápido sem sufocar o notebook nem o celular
    while (busy < MAX_PARALLEL && waiting.length) {
      (function (job) {
        busy++;
        PR.conn.api(job.path).then(function (blob) { icons[job.k] = URL.createObjectURL(blob); }, function (e) {
          if (e && e.status === 404) icons[job.k] = "none";  // sem ícone real: fica o glifo genérico
          else delete icons[job.k];                          // falha de rede: tenta de novo mais tarde
        }).then(function () { busy--; paintIcon(job.k); pump(); });
      })(waiting.shift());
    }
  }
  function loadAppIcons() { apps.forEach(function (a) { loadIcon("a:" + a.id, "/apps/" + a.id + "/icon"); }); }

  // ---------- ambientes ----------
  function current(e) { return envs.filter(function (x) { return x.id === e.id; })[0] || e; }  // após renomear, `e` fica velho
  function loadEnvs() { return PR.conn.api("/environments").then(function (l) { envs = l; renderEnvs(); }, PR.fail); }

  function renderEnvs() {
    $("#envs-box").hidden = !loaded;
    var toggle = $("#envs-toggle"), count = $("#envs-count");
    toggle.setAttribute("aria-expanded", envsOpen ? "true" : "false");
    $("#envs-body").hidden = !envsOpen;
    count.hidden = !envs.length; count.textContent = envs.length;
    $("#envs-empty").hidden = envs.length > 0;
    var chips = $("#envs"), list = $("#env-rows");
    chips.hidden = editing; list.hidden = !editing; chips.innerHTML = ""; list.innerHTML = "";
    envs.forEach(function (e) {
      if (!editing) {
        var c = document.createElement("button");
        c.className = "chip"; c.type = "button"; c.setAttribute("aria-pressed", "false");
        c.innerHTML = PR.icon("layers") + esc(e.name);
        c.addEventListener("click", function () { activate(e, c); });
        chips.appendChild(c);
        return;
      }
      var li = document.createElement("li");
      li.innerHTML = '<span class="tile-ic generic">' + PR.icon("layers") + '</span><input maxlength="40" aria-label="Nome do ambiente" value="' + esc(e.name) +
        '"><button class="chip" type="button">Apps (' + e.apps.length + ')</button>' +
        '<button class="icon-btn del" type="button" aria-label="Excluir ambiente ' + esc(e.name) + '">' + PR.icon("trash-2") + "</button>";
      $("input", li).addEventListener("change", function (ev) {
        var name = ev.target.value.trim(), now = current(e).name;
        if (!name || name === now) { ev.target.value = now; return; }
        PR.conn.api("/environments/" + e.id, "PUT", { name: name }).then(function (l) { envs = l; PR.toast("Nome alterado."); }, function (er) { PR.fail(er); loadEnvs(); });
      });
      $(".chip", li).addEventListener("click", function () { openEnvSheet(current(e)); });
      confirmDelete($(".del", li), e.name, function () {  // só o id importa aqui
        PR.conn.api("/environments/" + e.id, "DELETE").then(function (l) { envs = l; renderEnvs(); PR.toast("Ambiente excluído."); }, function (er) { PR.fail(er); loadEnvs(); });
      });
      list.appendChild(li);
    });
  }

  // Dois toques para excluir: evita remover sem querer.
  function confirmDelete(btn, name, run) {
    var t;
    btn.addEventListener("click", function () {
      if (!btn.classList.contains("confirm")) {
        btn.classList.add("confirm"); btn.setAttribute("aria-label", "Confirmar exclusão de " + name);
        PR.toast("Toque de novo para excluir “" + name + "”.");
        clearTimeout(t); t = setTimeout(function () { btn.classList.remove("confirm"); }, 3000);
        return;
      }
      run();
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

  $("#envs-toggle").addEventListener("click", function () {
    envsOpen = !envsOpen; PR.store.set("pr_envs_open", envsOpen ? "1" : "0"); renderEnvs();
  });
  $("#env-new").addEventListener("click", function () { openEnvSheet(null); });

  // ---------- criar/editar ambiente (nome + apps já cadastrados) ----------
  var envSheet = $("#env-sheet"), editingEnv = null, picked = {};
  function renderEnvList() {
    var list = $("#env-list"); list.innerHTML = "";
    if (!apps.length) { list.innerHTML = '<li aria-disabled="true"><span></span><span class="nm">Nenhum app cadastrado. Adicione apps antes.</span><span></span></li>'; return; }
    apps.forEach(function (a) {
      var li = document.createElement("li");
      li.setAttribute("role", "checkbox"); li.setAttribute("aria-checked", picked[a.id] ? "true" : "false"); li.tabIndex = 0;
      li.innerHTML = iconBox("a:" + a.id, a.kind) + '<span class="nm">' + esc(a.name) + '</span><span class="tag">' + (picked[a.id] ? "Incluído" : "") + "</span>";
      function toggle() { picked[a.id] = !picked[a.id]; renderEnvList(); }
      li.addEventListener("click", toggle);
      li.addEventListener("keydown", function (ev) { if (ev.key === " " || ev.key === "Enter") { ev.preventDefault(); toggle(); } });
      list.appendChild(li);
    });
  }
  function openEnvSheet(e) {
    editingEnv = e; picked = {}; if (e) e.apps.forEach(function (id) { picked[id] = true; });
    $("#env-title").textContent = e ? "Editar ambiente" : "Novo ambiente";
    $("#env-save").textContent = e ? "Salvar ambiente" : "Criar ambiente";
    $("#env-name").value = e ? e.name : "";
    renderEnvList(); envSheet.hidden = false;
    if (!e) $("#env-name").focus();
  }
  function closeEnvSheet() { envSheet.hidden = true; }
  function saveEnv() {
    var name = $("#env-name").value.trim();
    if (!name) { PR.toast("Dê um nome ao ambiente.", "error"); $("#env-name").focus(); return; }
    var ids = apps.filter(function (a) { return picked[a.id]; }).map(function (a) { return a.id; }), creating = !editingEnv;
    var body = { name: name, apps: ids };
    PR.conn.api(creating ? "/environments" : "/environments/" + editingEnv.id, creating ? "POST" : "PUT", body).then(function (l) {
      envs = l; closeEnvSheet();
      if (creating) { envsOpen = true; PR.store.set("pr_envs_open", "1"); }
      renderEnvs(); PR.toast(creating ? "Ambiente criado." : "Ambiente salvo.");
    }, PR.fail);
  }
  $("#env-save").addEventListener("click", saveEnv);
  $("#env-name").addEventListener("keydown", function (ev) { if (ev.key === "Enter") { ev.preventDefault(); saveEnv(); } });
  PR.$$("[data-close]", envSheet).forEach(function (el) { el.addEventListener("click", closeEnvSheet); });

  // ---------- matriz ----------
  function render() {
    $("#apps-loading").hidden = loaded || failed;
    $("#apps-error").hidden = loaded || !failed;
    $("#edit-toggle").hidden = !loaded;
    tiles.hidden = editing || !loaded; rows.hidden = !editing || !loaded; $("#add-app").hidden = !editing || !loaded;
    $("#apps-empty").hidden = apps.length > 0 || !loaded;
    $("#apps-empty").textContent = editing ? "Nenhum app na lista. Toque em Adicionar app." :
      "Nenhum app na lista. Toque em Editar e depois em Adicionar app.";
    $("#edit-toggle").textContent = editing ? "Concluir" : "Editar";
    $("#edit-toggle").setAttribute("aria-pressed", editing ? "true" : "false");
    var key = JSON.stringify([editing, apps]);
    if (key !== shown) {  // só reconstrói quando algo mudou: voltar à aba não pisca nem refaz os ícones
      shown = key;
      if (!editing) {
        tiles.innerHTML = apps.map(function (a) {
          return '<button class="tile" type="button" data-id="' + a.id + '">' + iconBox("a:" + a.id, a.kind) + '<span class="tile-name">' + esc(a.name) + "</span></button>";
        }).join("");
        rows.innerHTML = "";
      } else {
        tiles.innerHTML = ""; rows.innerHTML = "";
        apps.forEach(function (a, i) {
          var li = document.createElement("li");
          li.innerHTML = iconBox("a:" + a.id, a.kind) + '<input maxlength="40" aria-label="Nome do app" value="' + esc(a.name) + '">' +
            '<button class="icon-btn up" aria-label="Mover para cima"' + (i === 0 ? " disabled" : "") + ">" + PR.icon("chevron-up") + "</button>" +
            '<button class="icon-btn down" aria-label="Mover para baixo"' + (i === apps.length - 1 ? " disabled" : "") + ">" + PR.icon("chevron-down") + "</button>" +
            '<button class="icon-btn del" aria-label="Remover ' + esc(a.name) + '">' + PR.icon("trash-2") + "</button>";
          bindRow(li, a, i);
          rows.appendChild(li);
        });
      }
    }
    renderEnvs();
  }

  tiles.addEventListener("click", function (ev) {  // um único ouvinte para toda a matriz
    var tile = ev.target.closest ? ev.target.closest(".tile") : null;
    if (!tile || tile.classList.contains("busy")) return;
    var id = tile.getAttribute("data-id");
    for (var i = 0; i < apps.length; i++) if (apps[i].id === id) { launch(apps[i], tile); return; }
  });

  function launch(a, tile) {  // toque = abre/ativa no notebook, sem tela intermediária
    PR.buzz(14); tile.classList.add("ok", "busy");
    PR.conn.api("/apps/" + a.id + "/launch", "POST").then(null, PR.fail).then(function () {
      tile.classList.remove("busy");
      setTimeout(function () { tile.classList.remove("ok"); }, 700);
    });
  }

  function apply(list) { apps = list; render(); loadAppIcons(); }
  function reload() {
    return PR.conn.api("/apps").then(function (l) { loaded = true; failed = false; apply(l); return loadEnvs(); },
      function (e) { if (!loaded) { failed = true; render(); } else PR.fail(e); });
  }

  function bindRow(li, a, i) {
    var input = $("input", li);
    input.addEventListener("change", function () {
      var name = input.value.trim(), now = (apps.filter(function (x) { return x.id === a.id; })[0] || a).name;
      if (!name || name === now) { input.value = now; return; }
      PR.conn.api("/apps/" + a.id, "PATCH", { name: name }).then(function (l) { apps = l; shown = ""; PR.toast("Nome alterado."); }, function (e) { PR.fail(e); reload(); });
    });
    $(".up", li).addEventListener("click", function () { move(i, -1); });
    $(".down", li).addEventListener("click", function () { move(i, 1); });
    confirmDelete($(".del", li), a.name, function () {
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

  $("#edit-toggle").addEventListener("click", function () {
    editing = !editing;
    if (editing) envsOpen = true;  // ao editar, o gerenciamento dos ambientes fica à vista
    render();
  });
  $("#apps-retry").addEventListener("click", function () { failed = false; render(); reload(); });

  // ---------- adicionar (catálogo) ----------
  var catalog = [], sheet = $("#sheet"), list = $("#sheet-list");
  // Ícones do catálogo só são pedidos quando a linha aparece na tela (o catálogo pode ter centenas de itens).
  var seen = window.IntersectionObserver ? new IntersectionObserver(function (entries) {
    entries.forEach(function (en) {
      if (!en.isIntersecting) return;
      seen.unobserve(en.target);
      var k = en.target.getAttribute("data-icon");
      loadIcon(k, "/apps/catalog/" + encodeURIComponent(k.slice(2)) + "/icon");
    });
  }, { root: list }) : null;

  function renderCatalog() {
    var q = $("#sheet-search").value.trim().toLowerCase();
    if (seen) seen.disconnect();
    list.innerHTML = "";
    var shownItems = catalog.filter(function (c) { return !q || c.name.toLowerCase().indexOf(q) >= 0; });
    if (!shownItems.length) { list.innerHTML = '<li aria-disabled="true"><span></span><span class="nm">Nenhum app encontrado.</span><span></span></li>'; return; }
    shownItems.forEach(function (c) {
      var li = document.createElement("li");
      li.innerHTML = iconBox("c:" + c.key, c.kind) + '<span class="nm">' + esc(c.name) + '</span><span class="tag">' + (c.added ? "Na lista" : "") + "</span>";
      if (c.added) li.setAttribute("aria-disabled", "true");
      else li.addEventListener("click", function () {
        PR.conn.api("/apps", "POST", { key: c.key }).then(function (l) { closeSheet(); apply(l); PR.toast("App adicionado."); }, PR.fail);
      });
      list.appendChild(li);
      if (seen) seen.observe(li.firstChild); else loadIcon("c:" + c.key, "/apps/catalog/" + encodeURIComponent(c.key) + "/icon");
    });
  }
  function openSheet() {
    sheet.hidden = false; $("#sheet-search").value = ""; list.innerHTML = '<li aria-disabled="true"><span></span><span class="nm">Carregando…</span><span></span></li>';
    PR.conn.api("/apps/catalog").then(function (c) { catalog = c; renderCatalog(); }, function (e) { closeSheet(); PR.fail(e); });
  }
  function closeSheet() { sheet.hidden = true; }
  $("#add-app").addEventListener("click", openSheet);
  $("#sheet-search").addEventListener("input", renderCatalog);
  PR.$$("[data-close]", sheet).forEach(function (el) { el.addEventListener("click", closeSheet); });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape") { if (!sheet.hidden) closeSheet(); if (!envSheet.hidden) closeEnvSheet(); } });

  PR.on("state", function (st) {
    tiles.classList.toggle("is-offline", st === "offline");
    if (st === "online") { if (!loaded) reload(); else loadAppIcons(); }  // ao reconectar, retoma ícones que falharam
  });
  PR.on("view", function (v) {
    if (v === "apps" && PR.conn.state() === "online") reload();
    else if (v !== "apps" && editing) { editing = false; render(); }
  });
})();
