/* The Complexity page (E11-F5-01), like SonarQube: which functions are too complex and need rewriting, how the debt
   moves and which parts are clean. It asks complexity.json (lib/serve.py → lib/complexity_page.py) every five seconds
   while it is open, nothing from outside; the filters and an opened "Plan a rewrite" stay while it renders again. */
(() => {
  const Cx = window.Cx, $ = sel => document.querySelector(sel);
  /* #part=<folder> opens it filtered: the Architecture page links a part here (E11-F7-04) */
  const filters = { part: new URLSearchParams(location.hash.slice(1)).get("part") || "", language: "", plan: null };
  let state = null, last = "";

  const notYet = () => `<div class="card"><h3>Not measured yet</h3><p>The Complexity page shows what the quality step measured. Run <code>crissp check</code> (or <code>crissp check-all</code>); the page fills in when it is done.</p></div>`;

  function page(s, f) {
    const shown = { ...s, files: Cx.data.filtered(s.files, f) };
    return [Cx.gate.verdict(s.verdict), Cx.gate.ratings(s.parts), Cx.charts.charts(s), Cx.table.toolbar(s, f),
      Cx.table.candidates(s, f), Cx.treemap.treemap(shown.files), Cx.table.clean(s.clean)].join("");
  }

  function render() {
    if (window.Look) Look.brand(state.product, state.monogram, "Complexity");
    const count = state.quality ? Cx.data.plural(state.candidates.length, "candidate") : "not measured yet";
    $("#stamp").textContent = `${state.date ? `${state.date} · ` : ""}${count} · live`;
    $("#view").innerHTML = state.quality ? page(state, filters) : notYet();
  }

  const ACTIONS = [
    ["[data-plan]", el => { const i = Number(el.dataset.plan); filters.plan = filters.plan === i ? null : i; }],
    ["[data-part]", el => { filters.part = el.dataset.part; }],
    ["[data-copy]", el => { if (navigator.clipboard) navigator.clipboard.writeText(el.dataset.copy); el.textContent = "Copied"; return true; }],
  ];

  document.addEventListener("click", e => {
    const found = ACTIONS.map(([sel, act]) => [e.target.closest(sel), act]).find(([el]) => el);
    if (!found || !state) return;
    if (!found[1](found[0])) render();
  });

  document.addEventListener("change", e => {
    const el = e.target.closest("select[data-filter]");
    if (!el || !state) return;
    filters[el.dataset.filter] = el.value;
    filters.plan = null;
    render();
  });

  async function poll() {
    if (document.hidden) return;
    try {
      const r = await fetch("complexity.json", { cache: "no-store" });
      if (!r.ok) throw new Error(String(r.status));
      const data = await r.json(), text = JSON.stringify(data);
      if (text !== last) { last = text; state = data; render(); }
    } catch {
      if (!last) $("#view").innerHTML = `<div class="card">This page needs the crissp server: <code>crissp dashboard</code>, then open <code>/complexity</code>.</div>`;
    }
  }
  poll();
  setInterval(poll, 5000);
  document.addEventListener("visibilitychange", poll);
})();
