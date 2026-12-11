/* The Map tab (E7-F3-01): every screen the crawl, the project's own E2E tests and the walks found, by area, with its
   gaps: a screen no link reaches, one the crawl could not open, one no walk looks at. A shot opens enlarged. */
(() => {
  const ux = window.UX, { esc, badge } = window.Look;
  const REACH = ["no link reaches it", "the crawl could not open it"];
  const outOfReach = gap => REACH.some(r => gap.startsWith(r));
  const unreached = s => s.gaps.some(outOfReach);
  const SHOW = { gaps: unreached, unwalked: s => !s.walks.length };
  const source = from => (from === "test" ? "E2E test" : from);

  const notMapped = url => `<div class="card"><h3>The product is not mapped yet</h3><p>Run <code>crissp ux --map</code> while the product runs on <code>${esc(url)}</code>. It opens home and every walk's pages on the team's devices, follows the product's own links (read-only: it never signs out or deletes), adds the screenshots your E2E tests list in <code>crissp/uxsuite/results/test-shots/screens.json</code>, and the walks' own.</p></div>`;

  const kpis = (m, unwalked) => `<div class="grid kpis" style="margin-bottom:14px">
        <div class="card kpi"><div class="l">Screens</div><div class="v">${m.screens.length}</div><div class="s">in ${Object.keys(m.areas).length} area(s)</div></div>
        <div class="card kpi"><div class="l">Not reached</div><div class="v">${m.gaps}</div><div class="s">${m.crawled ? "no link gets there, or the crawl could not open it" : "no crawl yet: crissp ux --map"}</div></div>
        <div class="card kpi"><div class="l">No walk</div><div class="v">${unwalked}</div><div class="s">the team never looks at these</div></div>
        <div class="card kpi"><div class="l">Mapped</div><div class="v small">${esc(ux.minute(m.at))}</div><div class="s">${esc(m.url || "")}</div></div></div>`;

  function toolbar(m, show, unwalked) {
    const seg = [["all", `All ${m.screens.length}`], ["gaps", `Not reached ${m.gaps}`], ["unwalked", `No walk ${unwalked}`]];
    return `<div class="toolbar"><span class="seg" role="group" aria-label="Show">${seg.map(([k, l]) => `<button class="ghost small" data-goto="map?show=${k}" aria-pressed="${k === show}">${l}</button>`).join("")}</span>
        <span class="small muted">Map again: <code>crissp ux --map</code></span></div>`;
  }
  const skipped = m => ((m.skipped || []).length ? `<details class="card"><summary>${m.skipped.length} test screenshot(s) skipped</summary><ul class="small">${m.skipped.map(x => `<li>${esc(x)}</li>`).join("")}</ul></details>` : "");

  function thumb(s) {
    const first = s.shots.find(x => x.device === "laptop") || s.shots[0];
    if (!first) return '<div class="thumb none small muted">no picture</div>';
    return `<button class="shot thumb" data-view="map" data-key="${esc(s.key)}" data-i="${s.shots.indexOf(first)}" title="Enlarge"><img src="${esc(first.url)}" alt="${esc(s.title)}" loading="lazy"></button>`;
  }
  const listed = (list, text) => (list.length ? text(list) : "");
  const walksOf = s => listed(s.walks, ws => `<p class="small">Walks: ${ws.map(w => `<a href="#rounds?walk=${encodeURIComponent(w)}">${esc(w)}</a>`).join(", ")}</p>`);
  const otherShots = s => (s.shots.length > 1 ? `<div class="row">${s.shots.map((x, i) => `<button class="link small" data-view="map" data-key="${esc(s.key)}" data-i="${i}">${esc(x.device)} · ${esc(source(x.source))} ⤢</button>`).join("")}</div>` : "");

  const screenCard = s => `<article class="card screen ${unreached(s) ? "gap" : ""}">
            ${thumb(s)}
            <div class="row"><b>${esc(s.title)}</b>${badge("area", s.area)}</div><code class="small muted">${esc(s.key)}</code>
            <div class="row">${s.found_by.map(f => badge("ver", source(f))).join("")}${s.gaps.map(g => badge(outOfReach(g) ? "failed" : "missing", g)).join("")}</div>
            ${listed(s.linked_from, l => `<p class="small muted">Linked from ${l.map(esc).join(", ")}</p>`)}
            ${walksOf(s)}
            ${listed(s.tests, t => `<p class="small muted">Tests: ${t.map(esc).join(", ")}</p>`)}
            ${otherShots(s)}
          </article>`;

  ux.tabs.map = () => {
    const m = ux.S.map;
    if (!m) return notMapped(ux.S.url);
    const show = ux.query.get("show") || "all", list = m.screens.filter(SHOW[show] || (() => true));
    const unwalked = m.screens.filter(SHOW.unwalked).length;
    const areas = [...new Set(list.map(s => s.area))];
    return `${kpis(m, unwalked)}
      ${toolbar(m, show, unwalked)}
      ${skipped(m)}
      <div class="screens">${areas.flatMap(a => list.filter(s => s.area === a)).map(screenCard).join("") || '<div class="card">Nothing to show here.</div>'}</div>`;
  };
})();
