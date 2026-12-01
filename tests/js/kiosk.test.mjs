// Tela cheia + Wake Lock (static/js/kiosk.js) com navegador simulado: node --test "tests/js/*.test.mjs"
import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import vm from "node:vm";

const ctx = { globalThis: {}, Promise };
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(new URL("../../static/js/kiosk.js", import.meta.url), "utf8"), ctx);
const K = ctx.globalThis.PR.kiosk;
const tick = () => new Promise((r) => setTimeout(r, 0));

function sentinelFake() {
  const s = { released: false, listeners: {}, release() { s.released = true; (s.listeners.release || []).forEach((f) => f()); return Promise.resolve(); },
    addEventListener(ev, fn) { (s.listeners[ev] = s.listeners[ev] || []).push(fn); } };
  return s;
}
function make({ fullscreen = true, wake = true, fsFails = false, wakeFails = false, wakeWanted = true } = {}) {
  const log = { layout: [], saved: [], changes: 0, sentinels: [], wakeCalls: 0 };
  const doc = { hidden: false, fullscreenElement: null };
  const el = {};
  if (fullscreen) el.requestFullscreen = (opts) => { log.fsOpts = opts; if (fsFails) return Promise.reject(new Error("recusado")); doc.fullscreenElement = el; return Promise.resolve(); };
  doc.documentElement = el;
  if (fullscreen) doc.exitFullscreen = () => { doc.fullscreenElement = null; log.exited = true; return Promise.resolve(); };
  const nav = wake ? { wakeLock: { request: (t) => { log.wakeCalls++; log.wakeType = t;
    if (wakeFails) return Promise.reject(new Error("NotAllowedError")); const s = sentinelFake(); log.sentinels.push(s); return Promise.resolve(s); } } } : {};
  const k = K.create({ doc, nav, secure: wake, loadWake: () => wakeWanted, saveWake: (v) => log.saved.push(v),
    setLayout: (v) => log.layout.push(v), onChange: () => { log.changes++; } });
  return { k, doc, log, el };
}

test("entrar: layout compacto, tela cheia e tela ligada", async () => {
  const { k, log } = make();
  const s = await k.enter();
  assert.deepEqual(log.layout, [true]);
  assert.equal(log.fsOpts.navigationUI, "hide");
  assert.equal(log.wakeType, "screen");
  assert.deepEqual([s.active, s.fullscreen, s.wake], [true, true, "on"]);
});

test("sair libera a tela cheia e o Wake Lock", async () => {
  const { k, log } = make();
  await k.enter();
  k.exit();
  assert.deepEqual(log.layout, [true, false]);
  assert.ok(log.exited && log.sentinels[0].released);
  assert.deepEqual([k.info().active, k.info().fullscreen, k.info().wake], [false, false, "off"]);
});

test("sem Fullscreen API o painel funciona em modo compacto (fallback)", async () => {
  const { k, log } = make({ fullscreen: false });
  const s = await k.enter();
  assert.deepEqual([s.active, s.fullscreen, s.fullscreenSupported], [true, false, false]);
  assert.deepEqual(log.layout, [true]);
  k.exit();
  assert.deepEqual(log.layout, [true, false]);
});

test("tela cheia recusada pelo navegador não quebra: fica o layout compacto", async () => {
  const { k } = make({ fsFails: true });
  const s = await k.enter();
  assert.deepEqual([s.active, s.fullscreen], [true, false]);
});

test("versões com prefixo webkit também funcionam", async () => {
  const { k, doc, el } = make({ fullscreen: false });
  el.webkitRequestFullscreen = () => { doc.webkitFullscreenElement = el; };  // sem Promise, como nos navegadores antigos
  doc.webkitExitFullscreen = () => { doc.webkitFullscreenElement = null; };
  const s = await k.enter();
  assert.equal(s.fullscreen, true);
  k.exit();
  assert.equal(doc.webkitFullscreenElement, null);
});

test("sem Wake Lock (ex.: http) o modo continua e informa o estado", async () => {
  const { k } = make({ wake: false });
  const s = await k.enter();
  assert.deepEqual([s.active, s.wakeSupported, s.wake, s.secure], [true, false, "unsupported", false]);
  assert.match(K.wakeHint(s), /HTTPS/);
  assert.match(K.fullscreenMessage(s), /Tela cheia ativa\. Manter a tela ligada não está disponível/);
});

test("Wake Lock recusado pelo sistema vira estado, não erro", async () => {
  const { k } = make({ wakeFails: true });
  const s = await k.enter();
  assert.equal(s.wake, "denied");
  assert.match(K.wakeHint(s), /recusou/);
});

test("preferência desligada: não pede Wake Lock", async () => {
  const { k, log } = make({ wakeWanted: false });
  await k.enter();
  assert.equal(log.wakeCalls, 0);
  assert.equal(k.info().wake, "off");
});

test("ligar/desligar a preferência dentro do modo pede/solta o bloqueio e grava a escolha", async () => {
  const { k, log } = make({ wakeWanted: false });
  await k.enter();
  await k.setWake(true);
  assert.equal(k.info().wake, "on");
  await k.setWake(false);
  assert.ok(log.sentinels[0].released);
  assert.deepEqual(log.saved, [true, false]);
  assert.equal(k.info().wake, "off");
});

test("preferência fora do modo só é gravada", async () => {
  const { k, log } = make();
  await k.setWake(false);
  assert.equal(log.wakeCalls, 0);
  assert.deepEqual(log.saved, [false]);
});

test("sair da tela cheia pelo gesto do celular encerra o modo e libera tudo", async () => {
  const { k, doc, log } = make();
  await k.enter();
  doc.fullscreenElement = null;  // o usuário usou o botão/gesto Voltar
  k.onFullscreenChange();
  assert.equal(k.info().active, false);
  assert.deepEqual(log.layout, [true, false]);
  assert.ok(log.sentinels[0].released);
});

test("entrar na tela cheia avisa o estado sem encerrar o modo", async () => {
  const { k, doc } = make();
  await k.enter();
  k.onFullscreenChange();  // fullscreenElement ainda definido
  assert.equal(k.info().active, true);
  assert.ok(doc.fullscreenElement);
});

test("o sistema solta o Wake Lock (aba oculta) e ele é pedido de novo ao voltar", async () => {
  const { k, doc, log } = make();
  await k.enter();
  doc.hidden = true;
  log.sentinels[0].release();  // o navegador libera sozinho
  assert.equal(k.info().wake, "off");
  doc.hidden = false;
  k.onVisibility();
  await tick();
  assert.equal(log.wakeCalls, 2);
  assert.equal(k.info().wake, "on");
});

test("voltar à aba fora do modo não pede Wake Lock", async () => {
  const { k, log } = make();
  k.onVisibility();
  await tick();
  assert.equal(log.wakeCalls, 0);
});

test("sair enquanto o Wake Lock é pedido não deixa bloqueio preso", async () => {
  const { k, log } = make();
  const p = k.enter();
  k.exit();
  await p; await tick();
  assert.equal(k.info().active, false);
  assert.ok(log.sentinels.every((s) => s.released));
});

test("entrar duas vezes não duplica pedidos", async () => {
  const { k, log } = make();
  await k.enter(); await k.enter();
  assert.equal(log.wakeCalls, 1);
  assert.deepEqual(log.layout, [true]);
});

test("alternar entra e sai", async () => {
  const { k } = make();
  await k.toggle(); assert.equal(k.info().active, true);
  await k.toggle(); assert.equal(k.info().active, false);
});
