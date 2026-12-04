// Histórico de uso dos apps (static/js/usage.js), sem navegador: node --test "tests/js/*.test.mjs"
import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import vm from "node:vm";

const ctx = { globalThis: {} };
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(new URL("../../static/js/usage.js", import.meta.url), "utf8"), ctx);
const U = ctx.globalThis.PR.usage;
const app = (id, name) => ({ id, name });
const APPS = [app("a1", "Zoom"), app("a2", "Calculadora"), app("a3", "Chrome"), app("a4", "Câmera"), app("a5", "Bloco de Notas")];
const ids = (list) => Array.from(list, (a) => a.id);   // Array.from: array do mesmo contexto do teste (o módulo roda em outro `vm`)
const plain = (o) => JSON.parse(JSON.stringify(o));

test("sem histórico: ordem alfabética (acentos e caixa não atrapalham) e nada some", () => {
  assert.deepEqual(ids(U.sort(APPS, {})), ["a5", "a2", "a4", "a3", "a1"]);   // Bloco, Calculadora, Câmera, Chrome, Zoom
  const { top, rest } = U.split(APPS, {});
  assert.equal(top.length, 0);
  assert.equal(rest.length, APPS.length);
});

test("ordena do mais ao menos usado", () => {
  assert.deepEqual(ids(U.sort(APPS, { a1: 5, a3: 9, a2: 1 })), ["a3", "a1", "a2", "a5", "a4"]);
});

test("empate: ordem alfabética; sem nome igual, o id decide (ordem sempre estável)", () => {
  assert.deepEqual(ids(U.sort(APPS, { a1: 2, a2: 2, a3: 2 })), ["a2", "a3", "a1", "a5", "a4"]);
  const twins = [app("y", "App"), app("x", "App")];
  assert.deepEqual(ids(U.sort(twins, {})), ["x", "y"]);
  assert.deepEqual(ids(U.sort(twins.slice().reverse(), {})), ["x", "y"]);
});

test("a contagem é por id, nunca pelo nome visível (nomes iguais não se misturam)", () => {
  const twins = [app("p1", "Python"), app("p2", "Python")];
  const counts = U.record({}, "p2");
  assert.deepEqual(ids(U.sort(twins, counts)), ["p2", "p1"]);
});

test("record soma 1, não altera o original e ignora id inválido", () => {
  const base = { a1: 1 };
  const next = U.record(base, "a1");
  assert.equal(next.a1, 2);
  assert.equal(base.a1, 1);
  assert.deepEqual(plain(U.record(base, "")), base);
  assert.deepEqual(plain(U.record(base, null)), base);
  assert.equal(U.record({}, "novo").novo, 1);
});

test("usar um app o reposiciona imediatamente", () => {
  let counts = { a1: 3, a2: 2 };
  assert.deepEqual(ids(U.sort(APPS, counts)).slice(0, 2), ["a1", "a2"]);
  counts = U.record(U.record(counts, "a2"), "a2");
  assert.deepEqual(ids(U.sort(APPS, counts)).slice(0, 2), ["a2", "a1"]);
});

test("split: 'Mais utilizados' só com apps já usados, limitado, sem repetir e sem remover ninguém", () => {
  const many = Array.from({ length: 12 }, (_, i) => app("m" + i, "App " + String(i).padStart(2, "0")));
  const counts = Object.fromEntries(many.map((a, i) => [a.id, i + 1]));   // m11 é o mais usado
  const { top, rest } = U.split(many, counts);
  assert.equal(top.length, U.TOP);
  assert.deepEqual(ids(top), ["m11", "m10", "m9", "m8", "m7", "m6"]);
  assert.deepEqual(ids(rest), ["m5", "m4", "m3", "m2", "m1", "m0"]);   // o resto continua ordenado por uso
  assert.equal(top.length + rest.length, many.length);
  const few = U.split(APPS, { a3: 4 });
  assert.deepEqual([ids(few.top), few.rest.length], [["a3"], 4]);
});

test("parse: lê o que foi salvo e descarta lixo", () => {
  assert.deepEqual(plain(U.parse(JSON.stringify({ a1: 3, a2: 1 }))), { a1: 3, a2: 1 });
  for (const bad of ["", "{lixo", "null", "[1,2]", "42", '"x"', undefined]) assert.deepEqual(plain(U.parse(bad)), {}, String(bad));
  assert.deepEqual(plain(U.parse(JSON.stringify({ ok: 2, neg: -1, zero: 0, txt: "5", nan: null, frac: 2.9, obj: {} }))), { ok: 2, frac: 2 });
});

test("persistência: salvar e carregar devolve a mesma ordem", () => {
  const store = {};
  let counts = U.parse(store[U.KEY]);
  for (const id of ["a4", "a4", "a1", "a4", "a1", "a2"]) {
    counts = U.record(counts, id);
    store[U.KEY] = JSON.stringify(counts);
  }
  const reloaded = U.parse(store[U.KEY]);   // "recarregar a página"
  assert.deepEqual(ids(U.sort(APPS, reloaded)), ids(U.sort(APPS, counts)));
  assert.deepEqual(ids(U.sort(APPS, reloaded)).slice(0, 3), ["a4", "a1", "a2"]);
});

test("ids como __proto__ não contaminam o objeto de contagem", () => {
  const counts = U.record({}, "__proto__");
  assert.equal(({}).polluted, undefined);
  assert.equal(U.count(counts, "toString"), 0);
  assert.equal(({}).polluted, undefined);
  assert.equal(Object.getPrototypeOf(U.parse('{"__proto__": {"polluted": 1}}')) === Object.prototype, false);   // objeto do contexto do módulo
  assert.equal(U.parse('{"__proto__": {"polluted": 1}}').polluted, undefined);
});
