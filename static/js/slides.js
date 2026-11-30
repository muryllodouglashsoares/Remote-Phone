/* Controle de apresentações: dois botões grandes (slide anterior / próximo). */
(function () {
  "use strict";
  var PR = window.PR, $ = PR.$, overlay = $("#slides");

  function send(action) {
    PR.buzz(20);
    PR.conn.api("/slides", "POST", { action: action }).then(null, PR.fail);
  }
  $("#slide-prev").addEventListener("click", function () { send("previous"); });
  $("#slide-next").addEventListener("click", function () { send("next"); });
  $("#slides-btn").addEventListener("click", function () { overlay.hidden = false; });
  $("#slides-close").addEventListener("click", function () { overlay.hidden = true; });
  document.addEventListener("keydown", function (e) {
    if (overlay.hidden) return;
    if (e.key === "Escape") overlay.hidden = true;
    else if (e.key === "ArrowRight" || e.key === "PageDown") send("next");
    else if (e.key === "ArrowLeft" || e.key === "PageUp") send("previous");
  });
})();
