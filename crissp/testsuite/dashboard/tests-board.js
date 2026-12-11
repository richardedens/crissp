/* The Tests dashboard's Backlog tab: the backlog as a board, a lane per epic (its features as chips), a column per
   status, a card per PBI with since when it stands there and how it moved. Epic → feature → PBI, read from
   crissp/backlog/ by the crissp tool; only the product owner moves work to done. */
(() => {
  const T = window.Tests, R = T.run;
  if (!R?.B) return;
  const { esc, only } = T.kit;
  const { ago, when, step, moveWhere } = T.moves;
  const B = R.B, $ = sel => document.querySelector(sel);
  const COLUMNS = [["todo", "To do"], ["doing", "Doing"], ["review", "In review"], ["done", "Done"], ["parked", "Parked"]];
  const MEANS = { review: "waiting for the product owner", doing: "in progress" };

  function draw(query) {
    const p = new URLSearchParams(query), count = s => R.allPbis.filter(x => x.status === s).length;
    return `<div class="grid kpis five" style="margin-bottom:14px">${COLUMNS.map(([s, l]) => `<div class="card kpi"><div class="l">${l}</div>
        <div class="v st-${s}">${count(s)}</div><div class="s">${MEANS[s] || "PBIs"}</div></div>`).join("")}</div>
      <div class="toolbar"><select id="be" class="epics"><option value="">Every open epic</option>${B.epics.map(e => `<option value="${esc(e.id)}"${p.get("epic") === e.id ? " selected" : ""}>${esc(e.id)} · ${esc(e.title)}${e.done ? " (done)" : ""}</option>`).join("")}</select>
        <input type="search" id="bq" placeholder="Search PBIs…" value="${esc(p.get("q") || "")}"></div>
      <p class="muted small">Epic → feature → PBI, read from crissp/backlog/ by the crissp tool. Only the product owner moves work to done.</p>
      ${T.moves.notes()}
      <div class="board-head">${COLUMNS.map(([s, l]) => `<div class="st-${s}">${l}</div>`).join("")}</div><div id="lanes"></div>`;
  }

  const ux = x => only(x.ux, () => `<a class="badge area ux" href="../ux/#proposal=${encodeURIComponent(x.ux)}" title="The approved UX design this PBI came from">UX design</a>`);
  const since = x => `<div class="small ksince" title="${esc(when(x.since))}">here for ${ago(x.since).replace(" ago", "")}${(x.moves || []).at(-1)?.commit ? "" : ' · <b class="st-review">not committed</b>'}</div>`;
  const moves = x => only((x.moves || []).length, () => `<ul class="kmoves">${x.moves.map(m => `<li>${step(m)} <span class="muted">${esc(when(m.at))}</span> ${moveWhere(m)}</li>`).join("")}</ul>`);

  const card = x => `<div class="kcard"><div class="kid"><code>${esc(x.id)}</code><span>${ux(x)}${x.size ? `<span class="size">${esc(x.size)}</span>` : ""}</span></div>
      <div class="kt">${esc(x.title)}</div>${x.feature ? `<div class="small muted">${esc(x.feature.id)} · ${esc(x.feature.title)}</div>` : ""}
      ${only(x.since, () => since(x))}
      <details><summary class="small">details</summary>${moves(x)}<pre class="kblock">${esc(x.block)}</pre></details></div>`;

  function chip(f) {
    const done = f.pbis.filter(x => x.status === "done").length;
    return `<span class="chip st-${f.status}" title="${esc(f.status)}"><b>${esc(f.id)}</b> ${esc(f.title)} <span class="muted">${done}/${f.pbis.length}</span></span>`;
  }

  function chips(e) {
    if (e.features.length) return e.features.map(chip).join("");
    return e.items.length ? '<span class="muted small">no features yet: PBIs from before features</span>' : '<span class="muted small">no features yet</span>';
  }

  function lane(e, q) {
    const mine = R.pbisOf(e).filter(x => !q || (x.id + " " + x.title + " " + x.block).toLowerCase().includes(q));
    if (q && !mine.length) return "";
    return `<section class="lane"><header><h3>${esc(e.id)} · ${esc(e.title)}</h3><span class="muted small">${esc(e.file)}</span>
        <div class="chips">${chips(e)}</div></header>
        <div class="board">${COLUMNS.map(([s]) => `<div class="col">${mine.filter(x => x.status === s).map(card).join("")}</div>`).join("")}</div></section>`;
  }

  function fill() {
    const which = $("#be").value, q = $("#bq").value.trim().toLowerCase();
    const lanes = B.epics.filter(e => (which ? e.id === which : !e.done)).map(e => lane(e, q)).join("");
    $("#lanes").innerHTML = lanes || '<p class="muted">Nothing matches.</p>';
  }

  T.tabs.board = { draw, fill: () => { $("#be").onchange = fill; $("#bq").oninput = fill; fill(); } };
})();
