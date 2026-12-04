// Linha do tempo da música (static/js/timeline.js), sem navegador: node --test "tests/js/*.test.mjs"
import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import vm from "node:vm";

const ctx = { globalThis: {} };
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(new URL("../../static/js/timeline.js", import.meta.url), "utf8"), ctx);
const TL = ctx.globalThis.PR.timeline;
const T0 = 1_000_000;
const info = (pos, over = {}) => ({ key: "faixa-1", playing: true, timeline: { duration_ms: 240_000, position_ms: pos, seekable: true }, ...over });

test("formata o tempo como mm:ss (e h:mm:ss a partir de 1 h)", () => {
  assert.equal(TL.fmt(84_000), "01:24");
  assert.equal(TL.fmt(243_000), "04:03");
  assert.equal(TL.fmt(0), "00:00");
  assert.equal(TL.fmt(59_999), "00:59");
  assert.equal(TL.fmt(3_725_000), "1:02:05");
});

test("sem valor válido mostra --:-- (nada é inventado)", () => {
  for (const v of [null, undefined, NaN, -1, Infinity, "x"]) assert.equal(TL.fmt(v), "--:--", String(v));
});

test("sem linha do tempo do servidor, não há estado (barra indisponível)", () => {
  assert.equal(TL.sync(null, { key: "k", playing: true }, T0), null);
  assert.equal(TL.sync(null, { key: "k", playing: true, timeline: undefined }, T0), null);
  for (const bad of [{ duration_ms: 0, position_ms: 0 }, { duration_ms: -5, position_ms: 0 }, { duration_ms: 100 }, { duration_ms: 100, position_ms: -1 }])
    assert.equal(TL.sync(null, { key: "k", playing: true, timeline: bad }, T0), null, JSON.stringify(bad));
  assert.equal(TL.sync(info(1000), { key: "k", playing: true }, T0 + 5), null);   // o player deixou de informar: some a barra
});

test("tocando, a posição avança com o relógio local; pausada, fica parada", () => {
  const s = TL.sync(null, info(84_000), T0);
  assert.equal(TL.position(s, T0), 84_000);
  assert.equal(TL.position(s, T0 + 10_000), 94_000);
  const p = TL.sync(null, info(84_000, { playing: false }), T0);
  assert.equal(TL.position(p, T0 + 60_000), 84_000);
});

test("a posição nunca passa da duração nem fica negativa", () => {
  const s = TL.sync(null, info(239_000), T0);
  assert.equal(TL.position(s, T0 + 999_000), 240_000);
  assert.equal(TL.position(TL.seeked(s, -50, T0), T0), 0);
  assert.equal(TL.position(TL.seeked(s, 9e9, T0), T0), 240_000);
  assert.equal(TL.position(null, T0), 0);
});

test("pequenas diferenças não causam saltos; grandes são corrigidas", () => {
  const s = TL.sync(null, info(10_000), T0);
  const calm = TL.sync(s, info(10_000 + 5_000 + 700), T0 + 5_000);   // servidor 700 ms à frente: tolerado
  assert.equal(calm.pos, s.pos);   // manteve o relógio local (sem salto)
  assert.equal(TL.position(calm, T0 + 5_000), 15_000);
  const jump = TL.sync(s, info(100_000), T0 + 5_000);               // alguém buscou no próprio notebook
  assert.equal(TL.position(jump, T0 + 5_000), 100_000);
});

test("faixa nova reinicia a barra, mesmo que a posição pareça próxima", () => {
  const s = TL.sync(null, info(200_000), T0);
  const next = TL.sync(s, info(1_000, { key: "faixa-2" }), T0 + 1_000);
  assert.equal(next.key, "faixa-2");
  assert.equal(TL.position(next, T0 + 1_000), 1_000);
});

test("play/pause sincroniza imediatamente com o servidor", () => {
  const s = TL.sync(null, info(50_000), T0);
  const paused = TL.sync(s, info(53_200, { playing: false }), T0 + 3_000);
  assert.equal(paused.playing, false);
  assert.equal(TL.position(paused, T0 + 20_000), 53_200);
  const resumed = TL.sync(paused, info(53_200, { playing: true }), T0 + 20_000);
  assert.equal(resumed.playing, true);
  assert.equal(TL.position(resumed, T0 + 22_000), 55_200);
});

test("logo após buscar, o relógio local vale mais que a posição antiga que o player ainda informa", () => {
  let s = TL.sync(null, info(10_000), T0);
  s = TL.seeked(s, 150_000, T0 + 100);
  const guard = T0 + 100 + 1_500;
  const stale = TL.sync(s, info(10_800), T0 + 700, guard);          // player ainda não atualizou
  assert.equal(TL.position(stale, T0 + 700), 150_600);
  const later = TL.sync(stale, info(160_000), T0 + 5_000, guard);   // passada a janela, volta a obedecer o servidor se divergir
  assert.equal(TL.position(later, T0 + 5_000), 160_000);
});

test("seekable e duração acompanham o servidor", () => {
  const s = TL.sync(null, info(0), T0);
  assert.equal(s.seekable, true);
  const locked = TL.sync(s, info(1_000, { timeline: { duration_ms: 240_000, position_ms: 1_000, seekable: false } }), T0 + 1_000);
  assert.equal(locked.seekable, false);
  const longer = TL.sync(s, info(1_000, { timeline: { duration_ms: 300_000, position_ms: 1_000, seekable: true } }), T0 + 1_000);
  assert.equal(longer.dur, 300_000);
});
