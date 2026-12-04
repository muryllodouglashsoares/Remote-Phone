/* Histórico de uso dos apps (lógica pura, sem DOM: testável em Node).
   Guarda quantas vezes cada app foi realmente aberto, por id estável (o mesmo id que o notebook devolve em /api/apps),
   e ordena a lista: mais usados primeiro; empate = ordem alfabética (depois o id, para a ordem ser sempre a mesma). */
(function (global) {
  "use strict";
  var KEY = "pr_app_usage";   // localStorage: { "<id do app>": <vezes> }
  var TOP = 6;                // quantos apps entram em "Mais utilizados"
  var MAX_COUNT = 1000000;

  function own(o, k) { return Object.prototype.hasOwnProperty.call(o, k); }

  /* Texto salvo -> { id: n }. Qualquer coisa inválida (JSON quebrado, tipos errados, números ≤ 0) é descartada. */
  function parse(text) {
    var out = {}, raw, k, n;
    try { raw = JSON.parse(text); } catch (e) { return out; }
    if (!raw || typeof raw !== "object" || Array.isArray(raw)) return out;
    for (k in raw) {
      if (!own(raw, k)) continue;
      n = raw[k];
      if (typeof n === "number" && isFinite(n) && n >= 1) out[k] = Math.min(Math.floor(n), MAX_COUNT);
    }
    return out;
  }

  /* Devolve um objeto novo com +1 para o id (não altera o original). */
  function record(counts, id) {
    var out = {}, k;
    for (k in counts) if (own(counts, k)) out[k] = counts[k];
    if (typeof id === "string" && id) out[id] = Math.min((out[id] || 0) + 1, MAX_COUNT);
    return out;
  }

  function byName(a, b) {
    var x = String(a.name), y = String(b.name), c;
    try { c = x.localeCompare(y, "pt-BR", { sensitivity: "base" }); } catch (e) { c = x.toLowerCase() < y.toLowerCase() ? -1 : x.toLowerCase() > y.toLowerCase() ? 1 : 0; }
    return c || (a.id < b.id ? -1 : a.id > b.id ? 1 : 0);
  }

  function count(counts, id) { return own(counts, id) ? counts[id] : 0; }

  /* Todos os apps, do mais ao menos usado (empate: A-Z). Não remove nem filtra nada. */
  function sort(apps, counts) {
    return apps.slice().sort(function (a, b) { return (count(counts, b.id) - count(counts, a.id)) || byName(a, b); });
  }

  /* { top: até `limit` apps já usados, rest: todos os outros } — ambos na ordem de sort(); sem repetição. */
  function split(apps, counts, limit) {
    var all = sort(apps, counts), top = [], rest = [], max = limit == null ? TOP : limit;
    all.forEach(function (a) { (count(counts, a.id) > 0 && top.length < max ? top : rest).push(a); });
    return { top: top, rest: rest };
  }

  global.PR = global.PR || {};
  global.PR.usage = { KEY: KEY, TOP: TOP, parse: parse, record: record, sort: sort, split: split, count: count };
})(typeof window !== "undefined" ? window : globalThis);
