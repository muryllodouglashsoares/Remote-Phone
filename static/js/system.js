/* Ações do sistema: bloquear, suspender, capturar tela, reiniciar e desligar (com confirmação). */
(function () {
  "use strict";
  var PR = window.PR, $ = PR.$;
  var sheet = $("#sys-sheet"), body = $("#sys-body"), countdown = null;

  var ACTIONS = [
    { id: "lock", icon: "lock", label: "Bloquear" },
    { id: "sleep", icon: "moon", label: "Suspender" },
    { id: "screenshot", icon: "camera", label: "Capturar tela" },
    { id: "restart", icon: "rotate-cw", label: "Reiniciar", danger: true, verb: "Reiniciar" },
    { id: "shutdown", icon: "power", label: "Desligar", danger: true, verb: "Desligar" }
  ];

  function menu() {
    clearInterval(countdown);
    $("#sys-title").textContent = "Sistema";
    body.innerHTML = '<div class="act-grid">' + ACTIONS.map(function (a) {
      return '<button class="btn act' + (a.danger ? " danger" : "") + '" data-act="' + a.id + '">' + PR.icon(a.icon) + "<span>" + a.label + "</span></button>";
    }).join("") + "</div>";
    PR.$$("[data-act]", body).forEach(function (b) {
      b.addEventListener("click", function () { run(b.getAttribute("data-act")); });
    });
    body.insertAdjacentHTML("beforeend", '<div id="screen-opts"></div>');
    if (PR.kioskUI) PR.kioskUI.render($("#screen-opts"));  // preferências deste celular (manter a tela ligada)
  }

  function run(id) {
    PR.buzz(12);
    if (id === "lock") PR.conn.api("/system/lock", "POST").then(function () { close(); PR.toast("Notebook bloqueado."); }, PR.fail);
    else if (id === "sleep") PR.conn.api("/system/sleep", "POST").then(function () { close(); PR.toast("Suspendendo… o painel reconecta quando o notebook acordar."); }, PR.fail);
    else if (id === "screenshot") screenshot();
    else confirmPower(ACTIONS.filter(function (a) { return a.id === id; })[0]);
  }

  function screenshot() {
    PR.toast("Capturando…");
    PR.conn.api("/system/screenshot").then(function (blob) {
      var url = URL.createObjectURL(blob);
      $("#shot-img").src = url; $("#shot-save").href = url; $("#shot").hidden = false; close();
    }, PR.fail);
  }
  $("#shot-close").addEventListener("click", function () {
    $("#shot").hidden = true;
    URL.revokeObjectURL($("#shot-img").src); $("#shot-img").removeAttribute("src");
  });

  // Desligar/reiniciar: confirmação na tela + código de uso único exigido pelo servidor + contagem cancelável.
  function confirmPower(a) {
    $("#sys-title").textContent = a.label;
    body.innerHTML = '<div class="sys-msg"><h3>' + a.verb + ' o notebook?</h3><p>Haverá 10 segundos para cancelar.</p></div>' +
      '<div class="sys-actions"><button class="btn" id="sys-no">Cancelar</button><button class="btn solid" id="sys-yes">' + a.verb + "</button></div>";
    $("#sys-no").addEventListener("click", menu);
    $("#sys-yes").addEventListener("click", function () {
      $("#sys-yes").disabled = true;
      PR.conn.api("/system/confirmation", "POST", { action: a.id }).then(function (c) {
        return PR.conn.api("/system/" + a.id, "POST", { confirmation: c.code });
      }).then(function (r) { counting(a, r.seconds); }, function (e) { PR.fail(e); menu(); });
    });
  }

  function counting(a, seconds) {
    var left = seconds;
    function paint() {
      body.innerHTML = '<div class="sys-msg"><h3>' + (a.id === "restart" ? "Reiniciando" : "Desligando") + ' em</h3><div class="count">' + left +
        '</div></div><button class="btn solid add" id="sys-cancel" style="margin-top:0">Cancelar</button>';
      $("#sys-cancel").addEventListener("click", function () {
        PR.conn.api("/system/cancel", "POST").then(function (r) {
          PR.toast(r.cancelled ? "Operação cancelada." : "Nada para cancelar."); menu();
        }, PR.fail);
      });
    }
    paint();
    countdown = setInterval(function () {
      left -= 1;
      if (left <= 0) { clearInterval(countdown); body.innerHTML = '<div class="sys-msg"><h3>Executando…</h3><p>O painel reconecta quando o notebook voltar.</p></div>'; }
      else { var c = $(".count", body); if (c) c.textContent = left; }
    }, 1000);
  }

  function open() { menu(); sheet.hidden = false; }
  function close() { clearInterval(countdown); sheet.hidden = true; }
  $("#sys-btn").addEventListener("click", open);
  PR.$$("[data-close]", sheet).forEach(function (el) { el.addEventListener("click", function () { if (!$("#sys-cancel")) close(); else PR.toast("Use Cancelar para interromper."); }); });
})();
