/* The Tests dashboard's Tests tab (searchable, what failed first: F-71) and its E2E tab with the screenshots. */
(() => {
  const T = window.Tests, R = T.run;
  if (!R) return;
  const { badge, esc, human, only, where } = T.kit;
  const S = R.S, $ = sel => document.querySelector(sel);
  const ORDER = { failed: 0, skipped: 2 };  // F-71: what failed comes first
  const failure = (t, pre) => only(t.status === "failed", () => `<tr class="detail"><td colspan="4"><pre class="${pre}">${esc(t.detail)}</pre></td></tr>`);
  const option = (value, chosen, label = value) => `<option value="${value}" ${chosen === value ? "selected" : ""}>${label}</option>`;

  function draw(query) {
    const p = new URLSearchParams(query), keys = (S.unitSuites || Object.keys(S.suites)).filter(k => S.suites[k]);
    return `<div class="toolbar">
      <input type="search" id="q" placeholder="Search tests, files, descriptions…" value="${esc(p.get("q") || "")}">
      <select id="suite"><option value="">All suites</option>${keys.map(k => option(k, p.get("suite"), esc(S.suites[k].label))).join("")}</select>
      <select id="status"><option value="">Any status</option>${["passed", "failed", "skipped"].map(s => `<option ${p.get("status") === s ? "selected" : ""}>${s}</option>`).join("")}</select>
      <span id="count" class="muted small"></span></div>
      <div class="card" style="padding:0"><table><thead><tr><th>Status</th><th>Test</th><th>Where</th><th>Time</th></tr></thead><tbody id="rows"></tbody></table></div>`;
  }

  /* the tests the search, the suite, the status and a reference (a change's proof: ?ref=) leave */
  function chosen(filter) {
    const q = ($("#q")?.value || "").toLowerCase(), suite = $("#suite")?.value || "", status = $("#status")?.value || "";
    const found = t => !q || [t.name, t.module, t.doc, t.moduleDoc, t.file].join(" ").toLowerCase().includes(q);
    return R.unit.filter(t => (!suite || t.suite === suite) && (!status || t.status === status) && found(t) && (!filter || filter(t)));
  }

  function fillTests(filter) {
    const list = chosen(filter).sort((a, b) => (ORDER[a.status] ?? 1) - (ORDER[b.status] ?? 1));
    $("#count").textContent = `${list.length} of ${R.unit.length}`;
    $("#rows").innerHTML = list.map((t, i) => `<tr class="click" data-i="${i}"><td>${badge(t.status)}</td>
      <td class="tname"><b>${human(t.name)}</b><div class="small muted clamp">${esc(t.doc || t.moduleDoc)}</div></td>
      <td class="small">${where(t.file, t.abs, t.line)}</td><td class="muted small">${t.time}s</td></tr>
      ${failure(t, "log wrap")}`).join("")
      || `<tr><td colspan="4" class="muted">Nothing matches.</td></tr>`;
  }

  T.tabs.tests = {
    draw,
    fill: query => {
      const ref = new URLSearchParams(query).get("ref");
      const redraw = () => fillTests(ref ? t => t.id === ref || t.module === ref : null);
      ["#q", "#suite", "#status"].forEach(s => { $(s).oninput = redraw; });
      redraw();
    },
  };

  T.tabs.e2e = {
    draw: () => `<p class="muted">${esc(S.texts?.e2e ?? "The product as it runs, on throwaway data, driven over HTTP and in a browser.")}
      Screenshots are taken at the end of every browser test and at key moments.</p>
      <div class="card" style="padding:0"><table><thead><tr><th>Status</th><th>Test</th><th>Where</th><th>Time</th></tr></thead><tbody id="rows"></tbody></table></div>
      <h2>Screenshots</h2><div class="grid gallery">${S.screenshots.map(s => `<figure><img src="../results/e2e/shots/${esc(s)}" data-shot="${esc(s)}" alt="${esc(s)}"><figcaption>${human(s.replace(/\.png$/, ""))}</figcaption></figure>`).join("")
        || '<p class="muted">No screenshots (E2E skipped?).</p>'}</div>`,
    fill: () => {
      $("#rows").innerHTML = R.e2e.map(t => `<tr><td>${badge(t.status)}</td><td><b>${human(t.name)}</b><div class="small muted">${esc(t.doc)}</div></td>
      <td class="small">${where(t.file, t.abs, t.line)}</td><td class="muted small">${t.time}s</td></tr>
      ${failure(t, "log")}`).join("");
    },
  };
})();
