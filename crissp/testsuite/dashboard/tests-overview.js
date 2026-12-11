/* The Tests dashboard's Overview tab: the answer first (F-70), the tiles, the steps of the last run, the suites that
   ran tests, and the changes by area when there is more than one. */
(() => {
  const T = window.Tests, R = T.run;
  if (!R) return;
  const { badge, esc, only, short, stepLink } = T.kit;
  const S = R.S;

  function steps() {
    const rows = S.steps.map(s => `<li>${stepLink(s.key, `${badge(s.status)}<span class="sname" title="${esc(s.label)}">${esc(short(s.label))}</span><span class="muted small">${s.seconds}s</span>`)}</li>`).join("");
    return `<section><h2>Steps of the last run</h2>
          <div class="card flush"><ul class="steplist">${rows || `<li class="muted">No step log (collect.py was run on its own).</li>`}</ul></div></section>`;
  }

  /* a suite's row opens its tests; E2E has a tab of its own */
  function suite([k, s]) {
    const e2e = k === "e2e";
    return `<tr class="click" data-go="${e2e ? "e2e" : "tests"}" data-q="${e2e ? "" : "suite=" + k}">
            <td title="${esc(s.label)}"><b>${esc(short(s.label))}</b></td><td class="num">${s.tests}${s.skipped ? `<span class="muted small"> · ${s.skipped} skipped</span>` : ""}</td>
            <td class="num">${s.failed ? badge("failed", s.failed) : '<span class="muted">0</span>'}</td><td class="num muted">${s.time}s</td></tr>`;
  }

  function suites() {
    const ran = Object.entries(S.suites).filter(([, s]) => s.tests);
    return only(ran.length, () => `<section><h2>Test suites</h2>
          <div class="card flush"><table class="suites"><thead><tr><th>Suite</th><th class="num">Tests</th><th class="num">Failed</th><th class="num">Time</th></tr></thead><tbody>
          ${ran.map(suite).join("")}
          </tbody></table></div></section>`);
  }

  function area(a) {
    const cs = S.changes.filter(c => c.area === a), notyet = cs.filter(c => c.verdict !== "passed");
    const more = notyet.length > 6 ? `<li class="muted">and ${notyet.length - 6} more</li>` : "";
    const open = notyet.length ? `<ul class="small">${notyet.slice(0, 6).map(c => `<li>${badge(c.verdict)} ${esc(c.title)}</li>`).join("")}${more}</ul>`
      : '<div class="small muted">every change in this area has passing tests</div>';
    return `<div class="card click area-card" data-go="changes" data-q="area=${encodeURIComponent(a)}"><div class="label">${esc(a)}</div>
          <div class="v">${cs.length - notyet.length}<span class="unit">of ${cs.length} proven</span></div>
          ${open}</div>`;
  }

  function areas() {
    const all = [...new Set(S.changes.map(c => c.area))];
    return only(all.length > 1, () => `<h2>Changes by area</h2>
      <div class="grid areas">${all.map(area).join("")}</div>`);
  }

  T.tabs.overview = {
    draw: () => `${T.verdict.verdict()}
      <div class="grid kpis">
        ${T.tiles()}
      </div>
      <div class="cols2">
        ${steps()}
        ${suites()}
      </div>
      ${areas()}`,
  };
})();
