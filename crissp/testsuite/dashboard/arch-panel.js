/* The Architecture page (E11-F7-04): what a click on a part or a module shows: its callers, its callees, its endpoints,
   its tests and its complexity (with a link to /complexity), and a module's functions: the zoom's last level. */
(() => {
  const Arch = window.Arch, { esc, badge } = window.Look;
  const MAX = 12;

  const link = (id, kind = "module") => `<button class="link" data-node="${esc(id)}" data-kind="${kind}" title="${esc(id)}">${esc(kind === "part" ? id : Arch.model.name(id))}</button>`;
  function list(title, items, empty) {
    const more = items.length > MAX ? `<li class="muted">and ${items.length - MAX} more</li>` : "";
    const body = items.length ? `<ul class="refs">${items.slice(0, MAX).map(i => `<li>${i}</li>`).join("")}${more}</ul>` : `<p class="muted small">${empty}</p>`;
    return `<div class="block"><h4>${title} <span class="muted">${items.length}</span></h4>${body}</div>`;
  }

  const callersOf = (map, ids) => Arch.model.links(map).filter(([a, b]) => ids.includes(b) && !ids.includes(a)).map(([a]) => a);
  const calleesOf = (map, ids) => Arch.model.links(map).filter(([a, b]) => ids.includes(a) && !ids.includes(b)).map(([, b]) => b);
  const declared = (map, ids) => map.backend.endpoints.filter(e => ids.includes(e.module)).map(e => `<code>${esc(e.id)}</code> <span class="muted small">${e.callers.length} caller(s), ${e.tests.length} test(s)</span>`);
  const calls = (map, ids) => map.frontend.calls.filter(c => ids.includes(c.module)).map(c => `<code>${esc(`${c.method} ${c.path}`)}</code> ${c.endpoint ? `→ <code>${esc(c.endpoint)}</code>` : badge("failed", "no endpoint")}`);

  function complexityOf(files, cx, part) {
    const worst = Math.max(0, ...files.map(f => cx.worst[f] || 0));
    const over = files.flatMap(f => cx.over[f] || []);
    const href = `/dashboard/complexity.html#part=${encodeURIComponent(part)}`;
    return `<div class="block"><h4>Complexity</h4><p>Worst ${worst} · ${over.length} function(s) over the limits · <a href="${esc(href)}">open in Complexity</a></p></div>`;
  }

  function functions(m, cx) {
    const over = Object.fromEntries((cx.over[m.id] || []).map(c => [c.function, c]));
    const row = f => { const c = over[f.name.split(".").pop()]; return `<li><code>${esc(f.name)}</code> <span class="muted small">line ${f.line}${f.cognitive === undefined ? "" : `, cognitive ${f.cognitive}`}</span>${c ? ` ${badge("failed", `▲ ${c.over.join(", ")}`)}` : ""}</li>`; };
    return list("Functions", m.functions.map(row), "No function.");
  }

  function module(map, id, cx) {
    const m = Arch.model.module(map, id), ids = [id];
    const tests = m.tests.map(t => `<code>${esc(t)}</code>`);
    return `<h3 class="path">${esc(id)}</h3><p class="muted small">${m.side} · ${esc(m.layer)} · reached by ${m.reached.length} test(s) through what imports it</p>
      ${list("Callers", [...new Set(callersOf(map, ids))].map(c => link(c)), "Nothing imports or calls it.")}
      ${list("Callees", [...new Set(calleesOf(map, ids))].map(c => link(c)), "It uses no other part.")}
      ${list("Endpoints", [...declared(map, ids), ...calls(map, ids)], "No endpoint, no call to one.")}
      ${list("Tests", tests, "No test reaches it itself.")}${complexityOf(ids, cx, Arch.model.folder(id))}${functions(m, cx)}`;
  }

  function part(map, id, cx) {
    const ids = Arch.model.members(map, id).map(m => m.id), outside = list => [...new Set(list.map(Arch.model.folder))];
    const tests = new Set(Arch.model.members(map, id).flatMap(m => m.tests));
    return `<h3 class="path">${esc(id)}</h3><p><button class="primary" data-zoom="${esc(id)}">Zoom in: its ${ids.length} module(s)</button></p>
      ${list("Callers", outside(callersOf(map, ids)).map(p => link(p, "part")), "No other part uses it.")}
      ${list("Callees", outside(calleesOf(map, ids)).map(p => link(p, "part")), "It uses no other part.")}
      ${list("Endpoints", [...declared(map, ids), ...calls(map, ids)], "No endpoint, no call to one.")}
      <div class="block"><h4>Tests</h4><p>${tests.size} test file(s) reach its modules.</p></div>${complexityOf(ids, cx, id)}`;
  }

  Arch.panel = {
    details: (map, sel, cx) => `<section class="card panel" aria-label="Details">${sel.kind === "part" ? part(map, sel.id, cx) : module(map, sel.id, cx)}</section>`,
  };
})();
