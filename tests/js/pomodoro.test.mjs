// Lógica do Pomodoro (static/js/pomodoro.js), sem navegador: node --test "tests/js/*.test.mjs"
import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import vm from "node:vm";

const ctx = { globalThis: {} };
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(new URL("../../static/js/pomodoro.js", import.meta.url), "utf8"), ctx);
const P = ctx.globalThis.PR.pomo;
const MIN = 60000, T0 = 1_000_000;
const fresh = () => P.fresh({ work: 25, brk: 5 });

test("estado inicial", () => {
  const s = fresh();
  assert.deepEqual([s.phase, s.status, s.cycles, P.remaining(s, T0)], ["work", "idle", 0, 25 * MIN]);
});

test("iniciar, pausar e continuar preservam o tempo restante", () => {
  let s = P.start(fresh(), T0);
  assert.equal(P.remaining(s, T0 + 10 * MIN), 15 * MIN);
  s = P.pause(s, T0 + 10 * MIN);
  assert.equal(s.status, "paused");
  assert.equal(P.remaining(s, T0 + 99 * MIN), 15 * MIN);  // pausado não corre
  s = P.start(s, T0 + 20 * MIN);
  assert.equal(P.remaining(s, T0 + 25 * MIN), 10 * MIN);
});

test("iniciar duas vezes não zera nem acelera", () => {
  const s = P.start(fresh(), T0);
  assert.equal(P.start(s, T0 + MIN), s);
  assert.equal(P.pause(fresh(), T0).status, "idle");
});

test("tick antes do fim não gera evento", () => {
  const s = P.start(fresh(), T0);
  const r = P.tick(s, T0 + 25 * MIN - 1);
  assert.equal(r.finished, null);
  assert.equal(r.state, s);
});

test("foco termina: conta o ciclo e a pausa começa sozinha", () => {
  const r = P.tick(P.start(fresh(), T0), T0 + 25 * MIN);
  assert.equal(r.finished, "work");
  assert.deepEqual([r.state.phase, r.state.status, r.state.cycles], ["break", "running", 1]);
  assert.equal(P.remaining(r.state, T0 + 25 * MIN), 5 * MIN);
});

test("pausa termina: volta ao foco e ESPERA o usuário", () => {
  let s = P.tick(P.start(fresh(), T0), T0 + 25 * MIN).state;
  const r = P.tick(s, T0 + 30 * MIN);
  assert.equal(r.finished, "break");
  assert.deepEqual([r.state.phase, r.state.status, r.state.cycles], ["work", "idle", 1]);
  assert.equal(r.state.endAt, null);
});

test("suspensão do celular: avança uma única fase (não repete ciclos)", () => {
  const r = P.tick(P.start(fresh(), T0), T0 + 10 * 60 * MIN);
  assert.equal(r.state.cycles, 1);
  assert.equal(r.state.phase, "break");
});

test("pular fase", () => {
  let s = P.skip(fresh(), T0);  // parado: não inicia sozinho
  assert.deepEqual([s.phase, s.status, s.cycles], ["break", "paused", 1]);
  s = P.skip(s, T0);
  assert.deepEqual([s.phase, s.status], ["work", "idle"]);
  const running = P.skip(P.start(fresh(), T0), T0 + MIN);  // correndo: continua correndo
  assert.deepEqual([running.phase, running.status], ["break", "running"]);
});

test("reiniciar zera tudo; trocar de modo também", () => {
  const busy = P.skip(P.start(fresh(), T0), T0);
  assert.deepEqual([P.reset(busy).cycles, P.reset(busy).status, P.reset(busy).phase], [0, "idle", "work"]);
  const s = P.setPreset(P.PRESETS[1]);
  assert.deepEqual([s.work, s.brk, P.remaining(s, T0)], [50, 10, 50 * MIN]);
});

test("progresso do anel", () => {
  const s = P.start(fresh(), T0);
  assert.equal(P.progress(s, T0), 0);
  assert.equal(P.progress(s, T0 + 12.5 * MIN), 0.5);
});

test("persistência: ida e volta, dados inválidos e adulterados são rejeitados", () => {
  const s = P.start(fresh(), T0);
  assert.deepEqual(P.restore(P.serialize(s)), s);
  for (const bad of ["", "{", "null", "[]", '{"work":0,"brk":5}', '{"work":25,"brk":5,"phase":"x"}',
    JSON.stringify({ ...s, left: -5 }), JSON.stringify({ ...s, work: 9999 }), JSON.stringify({ ...s, endAt: "x" }),
    JSON.stringify({ ...s, cycles: -1 })]) {
    assert.equal(P.restore(bad), null, bad);
  }
});

test("recarregar a página depois do fim aplica a transição uma vez", () => {
  const saved = P.restore(P.serialize(P.start(fresh(), T0)));
  const r = P.tick(saved, T0 + 26 * MIN);
  assert.equal(r.finished, "work");
});
