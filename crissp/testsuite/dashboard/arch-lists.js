/* The Architecture page (E11-F7-04): what the map holds in numbers, the flow of each screen (its route, what it
   reaches, the calls it makes, the endpoints they reach and the modules behind them, down to the data) and the
   findings of the map, by kind. */
(() => {
  const Arch = window.Arch, { esc } = window.Look;
  const KINDS = [["cycle", "Import cycles"], ["layer", "Layer breaches"], ["unmatched-call", "Calls no endpoint answers"],
    ["unused-endpoint", "Endpoints nothing calls"], ["untested", "Untested"], ["risky", "Risky to touch"]];

  const chip = id => `<button class="link chip" data-node="${esc(id)}" data-kind="module" title="${esc(id)}">${esc(Arch.model.name(id))}</button>`;
  const step = (label, items) => (items.length ? `<li><span class="label">${label}</span> ${items.join(" ")}</li>` : "");

  /* what the endpoints' modules reach in turn: services, domain, data */
  function behind(map, endpoints) {
    const declared = map.backend.endpoints.filter(e => endpoints.includes(e.id)).map(e => e.module);
    const imports = Object.fromEntries(map.backend.modules.map(m => [m.id, m.imports]));
    const seen = new Set(declared), queue = [...declared];
    while (queue.length) {
      for (const next of imports[queue.shift()] || []) {
        if (seen.has(next)) continue;
        seen.add(next);
        queue.push(next);
      }
    }
    return [...seen];
  }

  function flow(map, f) {
    return `<li class="card flow"><h4><code>${esc(f.route)}</code> → ${chip(f.screen)}</h4><ol class="steps">
      ${step("Reaches", f.modules.filter(m => m !== f.screen).map(chip))}
      ${step("Calls", f.calls.map(c => `<code>${esc(c)}</code>`))}
      ${step("Endpoints", f.endpoints.map(e => `<code>${esc(e)}</code>`))}
      ${step("Down to", behind(map, f.endpoints).map(chip))}</ol></li>`;
  }

  const flows = map => `<section aria-label="Flows"><h2>Flows per screen</h2>${map.flows.length
    ? `<ul class="flows">${map.flows.map(f => flow(map, f)).join("")}</ul>`
    : `<p class="card muted">No screen with a route: the frontend's routes (React Router and the like) make the flows.</p>`}</section>`;

  const part = id => (id.includes("/") && !id.includes(" ") ? chip(id) : `<code>${esc(id)}</code>`);
  const finding = f => `<li>${esc(f.what)} <span class="small">${f.parts.map(part).join(" ")}</span></li>`;

  function findings(map) {
    const groups = KINDS.map(([kind, label]) => [label, map.findings.filter(f => f.kind === kind)]).filter(([, found]) => found.length);
    const body = groups.map(([label, found]) => `<details class="card"${found.length <= 5 ? " open" : ""}><summary><b>${label}</b> <span class="muted">${found.length}</span></summary>
      <ul class="found">${found.map(finding).join("")}</ul></details>`).join("");
    return `<section aria-label="Findings"><h2>Findings <span class="muted">${map.findings.length}</span></h2>${body || `<p class="card muted">Nothing found: no cycle, no breach, every call answered, every part tested.</p>`}</section>`;
  }

  const kpi = (label, value, sub) => `<div class="card kpi"><div class="l">${label}</div><div class="v">${value}</div><div class="s">${sub}</div></div>`;
  const kpis = map => `<section class="grid kpis" aria-label="The map">${kpi("Backend", map.backend.modules.length, `modules · ${map.backend.endpoints.length} endpoints`)}
      ${kpi("Frontend", map.frontend.modules.length, `modules · ${map.frontend.routes.length} screens · ${map.frontend.calls.length} calls`)}
      ${kpi("Findings", map.findings.length, `tests from ${esc(map.tests.source)}, ${map.tests.files.length} files`)}</section>`;

  Arch.lists = { kpis, flows, findings };
})();
