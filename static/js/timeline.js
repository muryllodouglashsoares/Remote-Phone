/* Linha do tempo da música (lógica pura, sem DOM: testável em Node).
   O notebook informa duração e posição REAIS da sessão de mídia; entre uma consulta e outra o painel apenas avança
   a posição com o relógio local (se estiver tocando). Sem `timeline` no servidor = sem barra: nada é inventado. */
(function (global) {
  "use strict";
  var DRIFT = 1500;  // ms: diferença tolerada entre o relógio local e a posição informada, antes de corrigir

  function pad(n) { return (n < 10 ? "0" : "") + n; }
  /* 84000 -> "01:24"; 3725000 -> "1:02:05"; sem valor -> "--:--" */
  function fmt(ms) {
    if (typeof ms !== "number" || !isFinite(ms) || ms < 0) return "--:--";
    var t = Math.floor(ms / 1000), h = Math.floor(t / 3600), m = Math.floor((t % 3600) / 60), s = t % 60;
    return h ? h + ":" + pad(m) + ":" + pad(s) : pad(m) + ":" + pad(s);
  }

  function copy(s, patch) { var o = {}, k; for (k in s) o[k] = s[k]; for (k in patch) o[k] = patch[k]; return o; }

  /* Estado: { key, dur, pos, at, playing, seekable } — `pos` valia no instante `at` (ms de relógio local). */
  function position(s, now) {
    if (!s) return 0;
    var p = s.pos + (s.playing ? now - s.at : 0);
    return Math.max(0, Math.min(p, s.dur));
  }

  function valid(t) {
    return t && typeof t === "object" && isFinite(t.duration_ms) && t.duration_ms > 0 && isFinite(t.position_ms) && t.position_ms >= 0;
  }

  /* Combina o estado atual com a resposta do servidor.
     info = { key: identificador da faixa, timeline: {duration_ms, position_ms, seekable} | undefined, playing }.
     - sem linha do tempo válida -> null (barra indisponível)
     - faixa nova, duração nova, play/pause -> adota o servidor (sincroniza)
     - logo após o usuário buscar (guardUntil) -> mantém o local: o player ainda pode informar a posição antiga
     - senão só corrige se o relógio local desviou mais que DRIFT (evita saltos a cada consulta) */
  function sync(prev, info, now, guardUntil) {
    var t = info && info.timeline;
    if (!valid(t)) return null;
    var next = { key: info.key, dur: t.duration_ms, pos: Math.min(t.position_ms, t.duration_ms), at: now, playing: !!info.playing, seekable: !!t.seekable };
    if (!prev || prev.key !== next.key || prev.dur !== next.dur || prev.playing !== next.playing) return next;
    if (guardUntil && now < guardUntil) return copy(prev, { seekable: next.seekable });
    if (Math.abs(position(prev, now) - next.pos) > DRIFT) return next;
    return copy(prev, { seekable: next.seekable });
  }

  /* O usuário escolheu `ms`: o estado local passa a valer a partir de agora. */
  function seeked(s, ms, now) {
    return s ? copy(s, { pos: Math.max(0, Math.min(ms, s.dur)), at: now }) : s;
  }

  global.PR = global.PR || {};
  global.PR.timeline = { fmt: fmt, position: position, sync: sync, seeked: seeked, DRIFT: DRIFT };
})(typeof window !== "undefined" ? window : globalThis);
