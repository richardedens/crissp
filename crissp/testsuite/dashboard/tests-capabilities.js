/* The Tests dashboard's Capabilities tab: what the product can do (results/capabilities.json), measured: exercised by
   a test, documented by a journey, under the threat model; searchable per kind and state. */
(() => {
  const T = window.Tests, R = T.run;
  if (!R) return;
  const { badge, esc, where } = T.kit;
  const S = R.S, all = S.capabilities || [], $ = sel => document.querySelector(sel);
  // the kinds of capability, as the product names them (groupLabel), else their key
  const GROUPS = Object.fromEntries(all.map(c => [c.group, c.groupLabel || c.group]));
  const STATES = { undocumented: c => c.documented === "missing" };

  function draw() {
    const n = f => all.filter(f).length;
    return `<div class="grid kpis" style="margin-bottom:14px">
        <div class="card kpi"><div class="l">Capabilities</div><div class="v">${all.length}</div><div class="s">from results/capabilities.json</div></div>
        <div class="card kpi"><div class="l">Exercised by a test</div><div class="v" style="color:var(--green)">${n(c => c.tested === "passed")}</div><div class="s">${n(c => c.tested === "untested")} not exercised · ${n(c => c.tested === "failed")} failing</div></div>
        <div class="card kpi"><div class="l">Documented by a journey</div><div class="v" style="color:var(--amber)">${n(c => c.documented !== "missing")}</div><div class="s">a journey shows it in use</div></div>
        <div class="card kpi"><div class="l">Under the threat model</div><div class="v">${n(c => c.threats.length)}</div><div class="s">capabilities a threat applies to</div></div></div>
      <p class="muted small">Measured, not maintained: a capability counts as exercised when a test ran the code that carries it out (coverage per test).</p>
      <div class="toolbar"><input type="search" id="cq2" placeholder="Search capabilities…"><select id="cg"><option value="">All kinds</option>${Object.entries(GROUPS).map(([k, v]) => `<option value="${k}">${v}</option>`).join("")}</select>
        <select id="cs2"><option value="">Any state</option><option value="untested">Not exercised</option><option value="failed">Failing</option><option value="undocumented">Not documented</option></select><span id="ccount" class="muted small"></span></div>
      <div class="card" style="padding:0"><table><thead><tr><th>Capability</th><th style="width:12%">Tested</th><th style="width:12%">Documented</th><th style="width:16%">Threats</th><th style="width:20%">Code</th></tr></thead><tbody id="caprows"></tbody></table></div>`;
  }

  const tested = c => (c.tested === "untested" ? badge("missing", "not exercised")
    : `<a href="#" data-captests="${esc(c.id)}">${badge(c.tested, `${c.testCount} test${c.testCount === 1 ? "" : "s"}`)}</a>`);
  const documented = c => (c.journeys.length ? `<a href="#journeys">${badge(c.documented, c.journeys.length === 1 ? "journey" : c.journeys.length + " journeys")}</a>` : badge("missing", "not yet"));

  function row(c) {
    const code = c.code[0];
    return `<tr><td><b>${esc(c.name)}</b> <code class="small muted">${esc(c.id)}</code>${c.description ? `<div class="small muted">${esc(c.description).slice(0, 160)}</div>` : ""}</td>
        <td>${tested(c)}</td>
        <td>${documented(c)}</td>
        <td class="small">${c.threats.map(t => `<span class="badge area">${esc(t)}</span>`).join(" ") || '<span class="muted">—</span>'}</td>
        <td class="small">${code ? where(code.file, code.abs || S.root + "/" + code.file, code.start) : ""}</td></tr>`;
  }

  /* the rows, a heading row where the kind changes */
  const heading = group => `<tr><td colspan="5" style="background:var(--panel2)"><b>${esc(GROUPS[group] || group)}</b></td></tr>`;

  function rows(list) {
    return list.map((c, i) => {
      const before = i ? list[i - 1].group : "";
      return (c.group === before ? "" : heading(c.group)) + row(c);
    }).join("");
  }

  function showTests(e) {
    const a = e.target.closest("[data-captests]");
    if (!a) return;
    e.preventDefault();
    const c = all.find(x => x.id === a.dataset.captests);
    alert(`${c.name}\n\nExercised by:\n${c.tests.join("\n")}`);
  }

  function fill() {
    const q = $("#cq2").value.toLowerCase(), g = $("#cg").value, st = $("#cs2").value;
    const state = STATES[st] || (c => c.tested === st);
    const list = all.filter(c => (!g || c.group === g) && (!q || [c.id, c.name, c.description].join(" ").toLowerCase().includes(q)) && (!st || state(c)));
    $("#ccount").textContent = `${list.length} of ${all.length}`;
    $("#caprows").innerHTML = rows(list);
    $("#caprows").onclick = showTests;
  }

  T.tabs.capabilities = { draw, fill: () => { ["#cq2", "#cg", "#cs2"].forEach(s => { $(s).oninput = fill; }); fill(); } };
})();
