/* Atalhos fixos da aba Controle (VS Code, GitHub, Firefox, Git Bash, Figma, Spotify).
   A lista é definida no notebook; o celular só recebe id, nome e se o app está disponível. */
(function () {
  "use strict";
  var PR = window.PR, $ = PR.$, T = PR.tiles;
  var box = $("#pinned"), view = $("#view-control"), list = [], shown = "";

  function render() {
    box.hidden = !list.length;
    var key = JSON.stringify(list);
    if (key === shown) return;
    shown = key;
    box.innerHTML = list.map(function (s) { return T.html("s", s); }).join("");
    T.mount(box, view);
  }
  function load() {
    PR.conn.api("/shortcuts").then(function (l) { list = l; render(); }, function () {});
  }

  T.onPress(box, "/shortcuts/");
  PR.on("state", function (st) {
    box.classList.toggle("is-offline", st === "offline");
    if (st === "online") load();
  });
  PR.on("view", function (v) { if (v === "control" && PR.conn.state() === "online") load(); });
})();
