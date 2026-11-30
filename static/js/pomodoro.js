/* Lógica pura do Pomodoro (sem DOM): testável em Node. Estado imutável; o relógio vem de fora (now em ms). */
(function (global) {
  "use strict";
  var MIN = 60000;
  var PRESETS = [{ work: 25, brk: 5 }, { work: 50, brk: 10 }, { work: 15, brk: 3 }];

  function fresh(preset, cycles) {
    return { work: preset.work, brk: preset.brk, phase: "work", status: "idle", endAt: null, left: preset.work * MIN, cycles: cycles || 0 };
  }
  function phaseMs(s, phase) { return (phase === "work" ? s.work : s.brk) * MIN; }
  function copy(s, patch) { var o = {}, k; for (k in s) o[k] = s[k]; for (k in patch) o[k] = patch[k]; return o; }

  function remaining(s, now) { return s.status === "running" ? Math.max(0, s.endAt - now) : s.left; }
  function progress(s, now) { var t = phaseMs(s, s.phase); return t ? 1 - remaining(s, now) / t : 0; }

  function start(s, now) { return s.status === "running" ? s : copy(s, { status: "running", endAt: now + s.left }); }
  function pause(s, now) { return s.status !== "running" ? s : copy(s, { status: "paused", left: remaining(s, now), endAt: null }); }
  function reset(s) { return fresh(s, 0); }
  function setPreset(preset) { return fresh(preset, 0); }

  // Avança de fase. natural=true: a fase terminou sozinha.
  // Foco -> pausa começa automaticamente; pausa -> foco espera o usuário (ninguém fica "focando" sozinho).
  function advance(s, now, natural) {
    if (s.phase === "work") {
      var left = s.brk * MIN, run = natural || s.status === "running";
      return copy(s, { phase: "break", cycles: s.cycles + 1, left: left, status: run ? "running" : "paused", endAt: run ? now + left : null });
    }
    var wl = s.work * MIN, keep = !natural && s.status === "running";
    return copy(s, { phase: "work", left: wl, status: keep ? "running" : "idle", endAt: keep ? now + wl : null });
  }
  function skip(s, now) { return advance(s, now, false); }

  // Chamado periodicamente. Devolve { state, finished } (finished = fase que acabou, ou null).
  function tick(s, now) {
    if (s.status !== "running" || now < s.endAt) return { state: s, finished: null };
    return { state: advance(s, now, true), finished: s.phase };  // avança uma única vez, mesmo após suspensão
  }

  function serialize(s) { return JSON.stringify(s); }
  function restore(text) {
    try {
      var s = JSON.parse(text), ok = { work: 1, brk: 1 };
      var valid = s && typeof s === "object" && isFinite(s.work) && isFinite(s.brk) && s.work >= 1 && s.work <= 180 &&
        s.brk >= 1 && s.brk <= 60 && (s.phase === "work" || s.phase === "break") &&
        (s.status === "idle" || s.status === "paused" || s.status === "running") && isFinite(s.left) && s.left >= 0 &&
        (s.status !== "running" || isFinite(s.endAt)) && isFinite(s.cycles) && s.cycles >= 0 && ok;
      return valid ? s : null;
    } catch (e) { return null; }
  }

  global.PR = global.PR || {};
  global.PR.pomo = { PRESETS: PRESETS, fresh: fresh, remaining: remaining, progress: progress, start: start, pause: pause,
    reset: reset, setPreset: setPreset, skip: skip, tick: tick, serialize: serialize, restore: restore };
})(typeof window !== "undefined" ? window : globalThis);
