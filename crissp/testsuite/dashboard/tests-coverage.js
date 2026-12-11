/* The Tests dashboard's Coverage tab: the gate (tests-gate.js), then per file of a suite its lines and branches, what
   is not covered yet a click away; filtered, sorted, and only the files the changes touched when asked. */
(() => {
  const T = window.Tests, R = T.run;
  if (!R) return;
  const { color, editor, esc, only, ranges, where } = T.kit;
  const S = R.S, $ = sel => document.querySelector(sel);
  const SORTS = {
    low: (a, b) => a.percent - b.percent,
    missing: (a, b) => b.missing - a.missing,
    branches: (a, b) => (a.branchPercent ?? 100) - (b.branchPercent ?? 100),
    file: (a, b) => a.file.localeCompare(b.file),
  };

  function draw(query) {
    const p = new URLSearchParams(query), keys = (S.coverageKeys || []).filter(k => S.coverage[k]);
    return T.gateBox() + `<div class="toolbar"><select id="cs">${keys.map(k => `<option value="${k}" ${p.get("suite") === k ? "selected" : ""}>${esc(S.suites[k].label)} · ${S.coverage[k].percent}%</option>`).join("")}</select>
      <input type="search" id="cq" placeholder="Filter files…"><label class="chk"><input type="checkbox" id="ct" ${p.get("touched") ? "checked" : ""}> only files touched in these changes</label>
      <select id="sort"><option value="file">Sort by file</option><option value="low">Lowest coverage first</option><option value="missing">Most uncovered lines</option><option value="branches">Lowest branch coverage first</option></select></div>
      <div class="card" style="padding:0"><table><thead><tr><th>File</th><th>Lines</th><th>Branches</th><th style="width:28%">Combined</th></tr></thead><tbody id="crows"></tbody></table></div>
      <p class="small muted">Measured with coverage.py while the tests ran. Lines: was every line run? Branches: did every decision (if/else, loops, conditional expressions)
      go both ways? Combined is coverage.py's total of both. Click a file for what is not covered yet.</p>`;
  }

  /* what is not covered yet in a file: its lines, and the decisions that never went one way */
  function uncovered(f, i) {
    const lines = ranges(f.missingLines).map(([a, b]) => `<a href="${editor(f.abs, a)}">${a === b ? a : a + "–" + b}</a>`).join(", ");
    return `<tr class="detail" hidden data-d="${i}"><td colspan="4"><div class="label">Uncovered lines</div><div class="lines">${lines || "none"}</div>
        ${only((f.missingBranches || []).length, () => `<div class="label" style="margin-top:8px">Untaken decision paths (line → where it would go; exit = leaves the function)</div>
        <div class="lines">${f.missingBranches.map(([a, b]) => `<a href="${editor(f.abs, a)}">${a} → ${b < 0 ? "exit" : b}</a>`).join(", ")}</div>`)}</td></tr>`;
  }

  function row(f, i) {
    return `<tr class="click" data-c="${i}"><td>${where(f.file, f.abs, 0)}
      ${R.touched.has(f.file) ? '<span class="badge area">changed</span>' : ""}</td>
      <td class="small">${f.linePercent ?? f.percent}% <span class="muted">· ${f.missing} of ${f.statements} open</span></td>
      <td class="small">${f.branches ? `${f.branchPercent}% <span class="muted">· ${f.branches - f.branchesCovered} of ${f.branches} open</span>` : '<span class="muted">—</span>'}</td>
      <td><div style="display:flex;gap:10px;align-items:center"><div class="bar" style="flex:1;--c:${color(f.percent)}"><i style="width:${f.percent}%"></i></div><b>${f.percent}%</b></div></td></tr>
      ${uncovered(f, i)}`;
  }

  function toggle(e) {
    const r = e.target.closest("tr[data-c]");
    if (!r || e.target.closest("a")) return;
    const d = $(`tr[data-d="${r.dataset.c}"]`);
    d.hidden = !d.hidden;
  }

  function fill() {
    const cov = S.coverage[$("#cs").value];
    if (!cov) return;
    const q = $("#cq").value.toLowerCase(), changedOnly = $("#ct").checked;
    const files = cov.files.filter(f => (!q || f.file.toLowerCase().includes(q)) && (!changedOnly || R.touched.has(f.file)));
    $("#crows").innerHTML = [...files].sort(SORTS[$("#sort").value] || SORTS.file).map(row).join("");
    $("#crows").onclick = toggle;
  }

  T.tabs.coverage = { draw, fill: () => { ["#cs", "#cq", "#ct", "#sort"].forEach(s => { $(s).oninput = fill; }); fill(); } };
})();
