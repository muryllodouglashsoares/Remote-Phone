/* Hora do notebook no cabeçalho. Usa o horário que o /status já traz (sem requisição extra); sem ele, o do celular. */
(function (global) {
  "use strict";
  var PR = global.PR = global.PR || {};
  var MIN = 60000, ISO = /^(\d{4})-(\d\d)-(\d\d)T(\d\d):(\d\d):(\d\d)([+-])(\d\d):(\d\d)$/;

  // "2026-11-30T16:04:12-03:00" -> { epoch (ms UTC), offsetMin }; null se o formato não for reconhecido.
  function parse(iso) {
    var m = ISO.exec(String(iso || ""));
    if (!m) return null;
    var offsetMin = (m[7] === "-" ? -1 : 1) * (+m[8] * 60 + +m[9]);
    return { epoch: Date.UTC(+m[1], +m[2] - 1, +m[3], +m[4], +m[5], +m[6]) - offsetMin * MIN, offsetMin: offsetMin };
  }

  // Diferença entre o relógio do notebook e o do celular. Só troca a referência se a diferença mudar de
  // verdade (>2 s): a variação de rede/arredondamento por segundo não pode fazer o minuto "piscar".
  function sync(ref, iso, nowMs) {
    var p = parse(iso);
    if (!p) return ref;
    var skew = p.epoch - nowMs;
    if (ref && ref.offsetMin === p.offsetMin && Math.abs(skew - ref.skew) <= 2000) return ref;
    return { skew: skew, offsetMin: p.offsetMin };
  }

  function pad(n) { return (n < 10 ? "0" : "") + n; }
  // "HH:mm" no fuso do notebook (ou do celular, enquanto não houver dado do notebook).
  function format(nowMs, ref) {
    var offset = ref ? ref.offsetMin : -new Date(nowMs).getTimezoneOffset();
    var d = new Date(nowMs + (ref ? ref.skew : 0) + offset * MIN);
    return pad(d.getUTCHours()) + ":" + pad(d.getUTCMinutes());
  }
  // Quanto falta para o próximo minuto (o relógio só é redesenhado quando o texto muda).
  function untilNextMinute(nowMs, ref) {
    var t = nowMs + (ref ? ref.skew : 0);
    return MIN - (((t % MIN) + MIN) % MIN) + 50;
  }

  PR.clock = { parse: parse, sync: sync, format: format, untilNextMinute: untilNextMinute };

  if (typeof document === "undefined" || !PR.$) return;
  var el = PR.$("#clock"), ref = null, timer;
  function paint() {
    var text = format(Date.now(), ref);
    if (el.textContent !== text) { el.textContent = text; el.setAttribute("datetime", text); }
    clearTimeout(timer);
    timer = setTimeout(paint, untilNextMinute(Date.now(), ref));
  }
  PR.on("status", function (s) { var next = sync(ref, s && s.time, Date.now()); if (next !== ref) { ref = next; paint(); } });
  document.addEventListener("visibilitychange", function () { if (!document.hidden) paint(); });  // timers dormem em 2º plano
  paint();
})(typeof window !== "undefined" ? window : globalThis);
