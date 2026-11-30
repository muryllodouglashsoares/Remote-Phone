// Testa as regras de segurança do pareamento no painel (node --test tests/js).
import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import vm from "node:vm";

const code = fs.readFileSync(new URL("../../static/js/connection.js", import.meta.url), "utf8");

function load(url, stored = {}) {
  const u = new URL(url);
  const storage = { ...stored };
  const replaced = [];
  const win = {
    location: { hash: u.hash, search: u.search, pathname: u.pathname, origin: u.origin },
    addEventListener() {},
  };
  const ctx = {
    window: win, URLSearchParams, setTimeout, clearTimeout, console,
    document: { hidden: false, addEventListener() {} },
    history: { replaceState: (_a, _b, p) => replaced.push(p) },
    localStorage: { getItem: (k) => storage[k] ?? null, setItem: (k, v) => { storage[k] = v; }, removeItem: (k) => { delete storage[k]; } },
    fetch: () => Promise.reject(new Error("offline")),
  };
  ctx.location = win.location;
  vm.createContext(ctx);
  vm.runInContext(code, ctx);
  return { conn: win.PR.conn, storage, replaced };
}

test("token no fragmento é guardado e removido da barra de endereço", () => {
  const { conn, storage, replaced } = load("http://192.168.0.5:8765/#t=abc123&alt=http%3A%2F%2Fnotebook.local%3A8765&v=apps");
  assert.equal(storage.pr_token, "abc123");
  assert.equal(storage.pr_alt, "http://notebook.local:8765");
  assert.deepEqual(replaced, ["/"]);
  assert.equal(conn.view(), "apps");
  assert.equal(conn.hasToken(), true);
});

test("formato antigo ?token= continua aceito", () => {
  const { storage } = load("http://192.168.0.5:8765/?token=legado");
  assert.equal(storage.pr_token, "legado");
});

test("alt fora da rede local é descartado (token não vaza para endereço forjado)", () => {
  for (const evil of ["http://evil.example:8765", "http://8.8.8.8:8765", "https://notebook.local", "javascript:alert(1)", "http://192.168.0.5.evil.com"]) {
    const { storage } = load(`http://192.168.0.5:8765/#t=tok&alt=${encodeURIComponent(evil)}`);
    assert.equal(storage.pr_alt ?? null, null, evil);
  }
});

test("alt sem token novo nunca é gravado", () => {
  const { storage } = load("http://192.168.0.5:8765/#alt=http%3A%2F%2F10.0.0.2%3A8765", { pr_token: "antigo" });
  assert.equal(storage.pr_token, "antigo");
  assert.equal(storage.pr_alt ?? null, null);
});

test("isLanOrigin", () => {
  const { conn } = load("http://192.168.0.5:8765/");
  for (const ok of ["http://notebook.local:8765", "http://192.168.1.2:8765", "http://10.1.1.1", "http://172.20.0.3:8765"])
    assert.equal(conn.isLanOrigin(ok), true, ok);
  for (const bad of ["http://172.32.0.1:8765", "http://example.com", "http://192.168.1.2:8765/x", "", null])
    assert.equal(conn.isLanOrigin(bad), false, String(bad));
});

test("sem token o estado é 'unpaired' e não há chamadas", async () => {
  const { conn } = load("http://192.168.0.5:8765/");
  assert.equal(conn.state(), "unpaired");
  await assert.rejects(conn.api("/status"), (e) => e.status === 401);
});
