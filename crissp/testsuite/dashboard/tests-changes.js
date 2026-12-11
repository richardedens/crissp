/* The Tests dashboard's Changes tab: each change with what was wrong, how it is fixed, where the code is and the tests
   that prove it; and the Known gaps tab: what the tests do not prove. */
(() => {
  const T = window.Tests, R = T.run;
  if (!R) return;
  const { badge, esc, only, where } = T.kit;
  const S = R.S;

  const code = s => s.code.split("\n").map((l, i) => `<span class="ln">${s.line + i}</span>${esc(l)}`).join("\n");
  const source = s => `
        <details class="src"><summary>${s.found ? "▸" : "⚠"} ${where(s.file, s.abs, s.line)} <span class="muted small">${esc(s.symbol)}</span>
          ${s.found ? "" : badge("missing", "symbol not found")}</summary>${s.found ? `<pre>${code(s)}</pre>` : ""}</details>`;
  const proof = p => `<li>${badge(p.status)} ${p.e2e ? '<span class="badge area">E2E</span>' : ""}
        <a href="#" data-test="${esc(p.e2e ? "e2e:" + p.ref : p.ref)}">${esc(p.ref)}</a>
        <span class="muted small">${p.tests.length > 1 ? p.tests.length + " tests" : ""}</span></li>`;
  const shot = s => `<img src="../results/e2e/shots/${esc(s)}" alt="${esc(s)}" data-shot="${esc(s)}">`;

  function change(c) {
    return `<article class="card change" id="c-${esc(c.id)}">
      <header>${badge(c.verdict, c.verdict === "passed" ? "proven" : c.verdict)}<h3>${esc(c.title)}</h3><span class="badge area">${esc(c.area)}</span><span class="badge ver">${esc(c.version)}</span></header>
      <div class="cols"><div><div class="label">What was wrong</div><p>${esc(c.problem)}</p></div><div><div class="label">How it is fixed</div><p>${esc(c.fix)}</p></div></div>
      <div><div class="label">Where in the source</div><div class="grid" style="gap:8px;margin-top:6px">${c.sources.map(source).join("")}</div></div>
      <div class="proof"><div class="label">Proof</div><ul>${c.proof.map(proof).join("")}</ul></div>
      ${only(c.screenshots.length, () => `<div><div class="label">Screenshots (E2E)</div><div class="thumbs" style="margin-top:6px">${c.screenshots.map(shot).join("")}</div></div>`)}
      ${only(c.gaps?.length, () => `<div><div class="label">Not covered</div><ul class="small muted">${c.gaps.map(g => `<li>${esc(g)}</li>`).join("")}</ul></div>`)}
    </article>`;
  }

  function draw(query) {
    const params = new URLSearchParams(query);
    const area = params.get("area") || "";
    const areas = [...new Set(S.changes.map(c => c.area))];
    const open = params.get("open");  // F-70: the Overview's "without a passing test" links here
    const list = S.changes.filter(c => (!area || c.area === area) && (!open || c.verdict !== "passed"));
    return `${only(open, () => `<p class="note">Showing the ${list.length} change(s) without a passing test. <a href="#changes">Show all</a></p>`)}<div class="toolbar"><select id="area"><option value="">All areas</option>${areas.map(a => `<option ${a === area ? "selected" : ""}>${esc(a)}</option>`).join("")}</select>
      <span class="muted small">Each change: what was wrong, how it is fixed, where the code is (click to open in VS Code), and the tests that prove it.</span></div>
      <div class="grid">${list.map(change).join("")}</div>`;
  }

  T.tabs.changes = {
    draw,
    fill: () => { document.querySelector("#area").onchange = e => T.go("changes", e.target.value ? "area=" + encodeURIComponent(e.target.value) : ""); },
  };

  T.tabs.gaps = {
    draw: () => {
      const per = S.changes.filter(c => c.gaps?.length);
      return `<div class="card"><p>What these tests do <b>not</b> prove, so nobody reads more into a green dashboard than is there.</p><ul class="gaps">${S.gaps.map(g => `<li>${esc(g)}</li>`).join("")}
      ${per.map(c => c.gaps.map(g => `<li><b>${esc(c.title)}:</b> ${esc(g)}</li>`).join("")).join("")}</ul></div>`;
    },
  };
})();
