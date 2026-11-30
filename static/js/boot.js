/* Inicialização: restaura a última área e liga a conexão. */
(function () {
  "use strict";
  var PR = window.PR;
  PR.showView(PR.conn.view() || PR.store.get("pr_view") || "control");
  PR.conn.start({
    onStatus: function (s) { PR.emit("status", s); },
    onState: function (st) { PR.emit("state", st); }
  });
})();
