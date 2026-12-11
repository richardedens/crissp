/* The Tests dashboard's Coverage tab, its gate: coverage may only go up. What dropped, the new and changed code (E1:
   diff coverage), the files that went up, the exceptions in the code with their reasons and the accepted drops. */
(() => {
  const T = window.Tests, R = T.run;
  if (!R) return;
  const { badge, esc, only, where } = T.kit;
  const S = R.S;
  const items = (list, draw) => list.map(x => `<li>${draw(x)}</li>`).join("");
  const at = x => where(x.file, S.root + "/" + x.file, x.line);

  function diffFiles(files) {
    return only(files.length, () => `<details style="margin-top:8px"><summary class="small">${files.length} changed file(s)</summary><ul class="small muted">${files.map(([f, r]) =>
        `<li>${esc(f)}: ${r.covered_lines}/${r.lines} lines, ${r.covered_branches}/${r.branches} branches</li>`).join("")}</ul></details>`);
  }

  function diffBox(d) {
    if (!d) return "";
    const head = `<div class="label" style="margin-top:10px">New and changed code${d.base ? ` since ${esc(d.base.slice(0, 10))}` : ""}</div>`;
    if (d.skipped) return head + `<p class="small muted">Not checked: ${esc(d.skipped)}</p>`;
    return head + `<p class="small">${badge(d.uncovered.length ? "failed" : "passed", `${d.percent}%`)}
      ${d.covered_lines} of ${d.lines} changed line(s) and ${d.covered_branches} of ${d.branches} branch(es) covered</p>
      ${only(d.uncovered.length, () => `<ul class="small">${items(d.uncovered, u => `${at(u)} <span class="muted">${esc(u.what)}</span>`)}</ul>`)}
      ${diffFiles(Object.entries(d.files || {}))}`;
  }

  const exception = x => `${at(x)} <span class="muted">no ${esc(x.kind)}:</span> ${esc(x.reason) || '<b style="color:var(--red)">no reason</b>'}`;

  function exceptions(g) {
    return g.exceptions.length ? `<ul class="small">${items(g.exceptions, exception)}</ul>` : '<p class="small muted">None: every line counts.</p>';
  }

  function gateBox() {
    const g = S.gate;
    if (!g) return "";
    const dropped = g.problems.filter(x => !x.endsWith("(new and changed code is fully covered)"));  // those are listed under the diff
    return `<div class="card" style="margin-bottom:14px"><header style="display:flex;gap:10px;align-items:center">${badge(g.ok ? "passed" : "failed", g.ok ? "gate green" : "gate red")}
      <h3>Coverage may only go up</h3><span class="muted small">baseline: crissp/testsuite/coverage-baseline.json</span></header>
      ${only(dropped.length, () => `<div class="label" style="margin-top:10px">What dropped</div><ul class="small">${items(dropped, esc)}</ul>`)}
      ${diffBox(g.diff)}
      ${only(g.raised.length, () => `<details style="margin-top:8px"><summary class="small">${g.raised.length} file(s) went up this run (baseline raised)</summary><ul class="small muted">${items(g.raised, esc)}</ul></details>`)}
      <div class="label" style="margin-top:10px">Exceptions in the code (# pragma: no cover — reason)</div>
      ${exceptions(g)}
      ${only(g.accepted?.length, () => `<div class="label" style="margin-top:10px">Accepted drops</div><ul class="small">${items(g.accepted, a => `${esc(a.at)} — ${esc(a.reason)}`)}</ul>`)}
    </div>`;
  }

  T.gateBox = gateBox;
})();
