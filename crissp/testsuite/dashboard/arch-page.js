/* The Architecture page (E11-F7-04): how the frontend and the backend work together, drawn from the code and the tests,
   always of the HEAD commit. It asks architecture.json (lib/serve.py → lib/architecture_page.py) every ten seconds
   while it is open; the zoom (parts → a part's modules → a module's functions) and the selection stay while it renders. */
(() => {
  const Arch = window.Arch, $ = sel => document.querySelector(sel), { esc } = window.Look;
  const view = { level: "parts", focus: null, selected: null };
  let state = null, last = "";


  const zoom = (level, label) => `<button class="ghost" data-level="${level}" aria-pressed="${view.level === level && !view.focus}">${label}</button>`;
  const crumbs = () => `<div class="toolbar" role="group" aria-label="Zoom">${zoom("parts", "Parts")}${zoom("modules", "Every module")}
      ${view.focus ? `<span class="crumb">Part <b>${esc(view.focus)}</b>: its modules</span>` : ""}
      <span class="muted small">Click a node for its callers, callees, endpoints, tests and complexity.</span></div>`;

  const hint = () => `<section class="card panel muted" aria-label="Details">Click a part or a module to see what calls it, what it calls, its endpoints, its tests and its complexity; a part zooms in to its modules, a module shows its functions.</section>`;

  /* the width the drawing has: the page's, less its margins and the card's padding; unknown (no window) is room enough */
  const room = () => (window.innerWidth ? Math.min(window.innerWidth, 1320) - (window.innerWidth > 800 ? 86 : 70) : Infinity);

  function page(s) {
    const graph = Arch.model.graph(s.map, view), selected = view.selected && view.selected.id;
    const panel = view.selected ? Arch.panel.details(s.map, view.selected, s.complexity) : hint();
    return `${crumbs()}<section class="card canvas" aria-label="The layers">${Arch.draw.svg(graph, selected, room())}</section>${panel}${Arch.lists.kpis(s.map)}
      ${Arch.lists.flows(s.map)}${Arch.lists.findings(s.map)}`;
  }

  function render() {
    if (window.Look) Look.brand(state.product, state.monogram, "Architecture");
    const commit = state.map && state.map.commit ? `commit ${state.map.commit.slice(0, 10)} · ` : "";
    $("#stamp").textContent = `${commit}live`;
    $("#view").innerHTML = state.map ? page(state) : `<div class="card">No map: crissp/testsuite/suites.json cannot be read. <code>crissp check</code> says what is wrong with it.</div>`;
  }

  /* a module that is not drawn now (from the parts, or from another part's list) is shown among its own part's */
  function select(el) {
    const id = el.dataset.node, kind = el.dataset.kind, part = Arch.model.folder(id);
    view.selected = { id, kind };
    const hidden = view.level === "parts" || (view.focus && view.focus !== part);
    if (kind === "module" && hidden) Object.assign(view, { level: "modules", focus: part });
  }

  const ACTIONS = [
    ["[data-node]", select],
    ["[data-zoom]", el => Object.assign(view, { level: "modules", focus: el.dataset.zoom })],
    ["[data-level]", el => Object.assign(view, { level: el.dataset.level, focus: null, selected: null })],
  ];
  function act(target) {
    const found = ACTIONS.map(([sel, fn]) => [target.closest(sel), fn]).find(([el]) => el);
    if (!found || !state) return;
    found[1](found[0]);
    render();
  }
  document.addEventListener("click", e => act(e.target));
  window.addEventListener("resize", () => { if (state && state.map) render(); });
  document.addEventListener("keydown", e => { if ((e.key === "Enter" || e.key === " ") && e.target.closest("[data-node]")) { e.preventDefault(); act(e.target); } });

  async function poll() {
    if (document.hidden) return;
    try {
      const r = await fetch("architecture.json", { cache: "no-store" });
      if (!r.ok) throw new Error(String(r.status));
      const data = await r.json(), text = JSON.stringify(data);
      if (text !== last) { last = text; state = data; render(); }
    } catch {
      if (!last) $("#view").innerHTML = `<div class="card">This page needs the crissp server: <code>crissp dashboard</code>, then open <code>/architecture</code>.</div>`;
    }
  }
  poll();
  setInterval(poll, 10000);
  document.addEventListener("visibilitychange", poll);
})();
