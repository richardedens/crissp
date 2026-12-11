/* The Tests dashboard: reads window.SUITE (results/data.js, written by crissp/testsuite/lib/collect.py) and draws it,
   a tab at a time; each tab is its own script (tests-*.js, through window.Tests). What differs per product (its
   name, steps, texts) comes with the data, from crissp/testsuite/suites.json. The look, the theme and the top bar are
   shared with the UX suite (crissp/look). No dependencies, loads nothing from outside. */
(() => {
  const T = window.Tests, R = T.run, $ = sel => document.querySelector(sel);
  if (!R) { $("#view").innerHTML = `<div class="card">No results yet. Run <code>crissp/check-all.sh</code>, then <code>crissp/test.sh --dashboard</code>.</div>`; return; }
  const S = R.S, stamp = $("#stamp");
  stamp.textContent = `Last run ${S.generatedAt} · ${String(S.root || "").split("/").filter(Boolean).pop() || ""}`;
  stamp.title = S.root || "";  /* the folder's name in sight, the whole path only on hover: a screenshot never shows a home folder */
  // live: the server (lib/serve.py) rebuilds the data when the backlog, a change or a run's results changed; the page
  // reloads when it did, on the same tab. Served without it (a plain file server) the page simply stays as it is.
  // A rebuild that failed is said here, so a page that says live is current (F-32).
  let seen = null;
  const said = stamp.textContent;
  async function poll() {
    if (document.hidden) return;
    try {
      const r = await fetch("stamp", { cache: "no-store" });
      if (!r.ok) return;
      const { stamp: now, error } = await r.json();
      if (seen !== null && now !== seen) { location.reload(); return; }
      seen = now;
      stamp.textContent = said + (error ? ` · not current, the data was not rebuilt: ${error}` : " · live");
      stamp.classList.toggle("stale", !!error);
    } catch { /* the server is gone: keep what is shown */ }
  }
  poll(); setInterval(poll, 3000);
  if (window.Look) Look.brand(S.product, S.monogram, "Tests");

  // a tab for what the product has: the backlog, capabilities, journeys, threats and E2E only once there is something to show
  const capabilities = (S.capabilities || []).length;
  const HAS = { board: Boolean(R.B), capabilities: capabilities > 0, journeys: R.journeys.length > 0, threats: R.threatCount > 0, e2e: R.e2e.length > 0 };
  const TABS = [["overview", "Overview"], ["board", "Backlog", R.allPbis.filter(p => p.status !== "done").length],
    ["changes", "Changes", S.changes.length], ["tests", "Tests", R.unit.length], ["coverage", "Coverage"],
    ["capabilities", "Capabilities", capabilities], ["journeys", "Journeys", new Set(R.journeys.map(j => j.id)).size],
    ["threats", "Threat model", R.threatCount], ["e2e", "E2E", R.e2e.length],
    ["steps", "Runs & logs", S.steps.length], ["gaps", "Known gaps", S.gaps.length]].filter(([k]) => HAS[k] ?? true);
  let tab = location.hash.slice(1).split("?")[0] || "overview";
  const nav = $("#tabs");
  const count = n => (n === undefined ? "" : `<span class="n">${n}</span>`);
  const drawTabs = () => { nav.innerHTML = TABS.map(([k, l, n]) => `<button role="tab" data-k="${k}" aria-selected="${k === tab}">${l}${count(n)}</button>`).join(""); };

  function render(query = location.hash.split("?")[1] || "") {
    const shown = T.tabs[tab] || T.tabs.gaps;
    $("#view").innerHTML = shown.draw(query);
    if (shown.fill) shown.fill(query);
  }

  T.go = (k, query = "") => { tab = k; location.hash = k + (query ? "?" + query : ""); drawTabs(); render(query); window.scrollTo(0, 0); };
  nav.onclick = e => { const b = e.target.closest("button"); if (b) T.go(b.dataset.k); };
  window.addEventListener("hashchange", () => {
    const [k, q] = location.hash.slice(1).split("?");
    if (!k || k === tab) return;
    tab = k; drawTabs(); render(q || "");
  });

  drawTabs();
  render();
})();
