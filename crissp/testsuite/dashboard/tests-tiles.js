/* The Tests dashboard's overview, the tiles: the tests, the coverage per suite and of the changed files, the changes
   proven, the coverage gate, the code quality and E2E. Each a click away from its own tab; a tile only for what ran. */
(() => {
  const T = window.Tests, R = T.run;
  if (!R) return;
  const { color, esc, only, pct, plural, ring, short } = T.kit;
  const S = R.S, sum = (files, field) => files.reduce((n, f) => n + f[field], 0);
  const green = ok => (ok ? "var(--green)" : "var(--red)");

  function tests() {
    const skipped = R.tests.filter(t => t.status === "skipped").length, failed = R.failed;
    const passing = pct(R.tests.filter(t => t.status === "passed").length, R.tests.length - skipped);
    return `<div class="card kpi row click" data-go="tests" data-q="${failed ? "status=failed" : ""}">${ring(passing, passing + "%", green(!failed))}<div class="kbody"><div class="l">Tests</div>
          <div class="v">${R.tests.length - failed - skipped}<span class="unit">of ${R.tests.length} pass</span></div>
          <div class="s">${failed ? `<b style="color:var(--red)">${failed} failing</b>` : "none failing"}${skipped ? ` · ${skipped} skipped` : ""}</div></div></div>`;
  }

  function coverage(key) {
    const c = S.coverage[key], p = c.linePercent ?? c.percent;
    return `<div class="card kpi row click" data-go="coverage" data-q="suite=${key}">${ring(p, p + "%", color(p))}
      <div class="kbody"><div class="l">Coverage · ${esc(short(S.suites[key]?.label ?? key))}</div><div class="v">${p}%<span class="unit">of lines</span></div>
      <div class="s">${c.branches ? `${c.branchPercent}% of branches · ` : ""}${c.full ?? "?"} of ${c.files.length} files at 100%</div></div></div>`;
  }

  function changed(cov) {
    const files = cov.files.filter(f => R.touched.has(f.file));
    if (!files.length) return `<div class="card kpi row">${ring(100, "–", "var(--line)")}<div class="kbody"><div class="l">Changed files</div>
          <div class="v">None</div><div class="s">no Python file changed in these releases</div></div></div>`;
    const covered = pct(sum(files, "covered"), sum(files, "statements"));
    return `<div class="card kpi row">${ring(covered, covered + "%", color(covered))}<div class="kbody"><div class="l">Changed files</div>
          <div class="v">${covered}%<span class="unit">covered</span></div><div class="s">${plural(files.length, "Python file")} changed in these releases</div></div></div>`;
  }

  function changes() {
    const all = S.changes.length, open = all - R.proven;
    return `<div class="card kpi row click" data-go="changes" data-q="${open ? "open=1" : ""}">${ring(pct(R.proven, all), `${R.proven}/${all}`, open ? "var(--amber)" : "var(--green)")}
          <div class="kbody"><div class="l">Changes proven</div><div class="v">${R.proven}<span class="unit">of ${all}</span></div>
          <div class="s">${open ? `<b style="color:var(--amber)">${plural(open, "change")} without a passing test</b>` : "every change has passing tests"}</div></div></div>`;
  }

  // E1: diff coverage, every line added or changed since the baseline's commit must be covered
  function diffLine(d) {
    if (!d) return "";
    return d.skipped ? " · diff coverage skipped" : ` · changed code ${d.percent}% covered`;
  }

  function gate(g) {
    return `<div class="card kpi row click" data-go="coverage">${ring(100, g.ok ? "✓" : "✗", green(g.ok))}
          <div class="kbody"><div class="l">Coverage gate</div><div class="v">${g.ok ? "Holds" : plural(g.problems.length, "drop")}</div>
          <div class="s">coverage may only go up${diffLine(g.diff)}</div></div></div>`;
  }

  function e2e() {
    const passed = R.e2e.filter(t => t.status === "passed").length;
    return `<div class="card kpi row click" data-go="e2e">${ring(pct(passed, R.e2e.length), `${passed}/${R.e2e.length}`, "var(--teal)")}
          <div class="kbody"><div class="l">E2E in a browser</div><div class="v">${R.e2e.length}</div><div class="s">${plural(S.screenshots.length, "screenshot")}</div></div></div>`;
  }

  const keys = S.coverageKeys || [];
  T.tiles = () => [only(R.tests.length, tests), T.verdict.lint(), T.verdict.security(),
    ...keys.slice(0, 2).map(k => only(S.coverage[k], () => coverage(k))), only(S.coverage[keys[0]], () => changed(S.coverage[keys[0]])),
    only(S.changes.length, changes), only(S.gate, () => gate(S.gate)), T.verdict.quality(), only(R.e2e.length, e2e)].join("\n        ");
})();
