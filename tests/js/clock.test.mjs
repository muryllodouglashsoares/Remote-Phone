// Hora do notebook no cabeçalho (static/js/clock.js), sem navegador: node --test "tests/js/*.test.mjs"
import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import vm from "node:vm";

const ctx = { globalThis: {} };
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(new URL("../../static/js/clock.js", import.meta.url), "utf8"), ctx);
const C = ctx.globalThis.PR.clock;
const T = Date.UTC(2026, 10, 30, 19, 4, 12); // 16:04:12 em -03:00

test("lê a hora local do notebook com o fuso", () => {
  assert.deepEqual({ ...C.parse("2026-11-30T16:04:12-03:00") }, { epoch: T, offsetMin: -180 });
  assert.equal(C.parse("2026-06-01T09:00:00+05:30").offsetMin, 330);
});

test("rejeita formatos inesperados sem lançar", () => {
  for (const bad of [undefined, null, "", "agora", "2026-11-30 16:04:12", "2026-11-30T16:04:12Z", 123, {}]) assert.equal(C.parse(bad), null);
});

test("mostra HH:mm no fuso do NOTEBOOK, mesmo que o celular esteja em outro", () => {
  const ref = C.sync(null, "2026-11-30T16:04:12-03:00", T);
  assert.equal(C.format(T, ref), "16:04");
  assert.equal(C.format(T + 56 * 60000, ref), "17:00");
  const tokyo = C.sync(null, "2026-12-01T04:04:12+09:00", T);
  assert.equal(C.format(T, tokyo), "04:04");
});

test("corrige a diferença entre o relógio do celular e o do notebook", () => {
  const phoneNow = T + 7 * 60000; // celular adiantado 7 min
  const ref = C.sync(null, "2026-11-30T16:04:12-03:00", phoneNow);
  assert.equal(C.format(phoneNow, ref), "16:04");
});

test("uma variação pequena não troca a referência (o minuto não pisca)", () => {
  const ref = C.sync(null, "2026-11-30T16:04:12-03:00", T);
  assert.equal(C.sync(ref, "2026-11-30T16:04:13-03:00", T + 400), ref);
  assert.notEqual(C.sync(ref, "2026-11-30T16:34:12-03:00", T), ref); // mudança real (relógio acertado)
  assert.notEqual(C.sync(ref, "2026-11-30T16:04:12-02:00", T), ref); // mudança de fuso
});

test("sem dado válido mantém a referência anterior", () => {
  const ref = C.sync(null, "2026-11-30T16:04:12-03:00", T);
  assert.equal(C.sync(ref, "lixo", T), ref);
  assert.equal(C.sync(null, "lixo", T), null);
});

test("sem referência usa o fuso do celular", () => {
  const now = Date.now(), d = new Date(now);
  assert.equal(C.format(now, null), String(d.getHours()).padStart(2, "0") + ":" + String(d.getMinutes()).padStart(2, "0"));
});

test("agenda a próxima atualização no virar do minuto", () => {
  const ref = C.sync(null, "2026-11-30T16:04:12-03:00", T);
  const wait = C.untilNextMinute(T, ref);
  assert.equal(wait, 48000 + 50);
  assert.equal(C.format(T + wait, ref), "16:05");
  assert.ok(C.untilNextMinute(T, null) > 0 && C.untilNextMinute(T, null) <= 60050);
});
