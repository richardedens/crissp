/* The Tests dashboard's Threat model tab: per trust boundary each threat, the control that should stop it and the
   tests that prove it does (crissp/testsuite/threats.json). */
(() => {
  const T = window.Tests, R = T.run;
  if (!R) return;
  const { badge, esc } = T.kit;
  const LABEL = { passed: "proven", untested: "not tested yet", failed: "failing", missing: "test not found" };
  const boundaries = () => R.S.threats?.boundaries || [];

  const proof = x => x.proof.map(p => `${badge(p.status)} <a href="#" data-test="${esc(p.ref)}">${esc(p.ref)}</a>`).join("<br>") || '<span class="muted">—</span>';
  const threat = x => `<tr><td>${badge(x.status === "untested" ? "missing" : x.status, LABEL[x.status])}</td><td><b>${esc(x.id)}</b> ${esc(x.threat)}${x.note ? `<div class="small muted">${esc(x.note)}</div>` : ""}</td>
          <td class="small">${esc(x.control)}</td><td class="small">${proof(x)}</td></tr>`;
  const boundary = b => `<h2>${esc(b.id)} · ${esc(b.name)}</h2><div class="card" style="padding:0"><table><thead><tr><th style="width:9%">Status</th><th style="width:31%">Threat</th><th style="width:28%">Control</th><th>Proof</th></tr></thead><tbody>
        ${b.threats.map(threat).join("")}
      </tbody></table></div>`;

  function draw() {
    const all = boundaries().flatMap(b => b.threats);
    const count = s => all.filter(x => x.status === s).length;
    return `<div class="grid kpis" style="margin-bottom:14px">
        <div class="card kpi"><div class="l">Threats</div><div class="v">${all.length}</div><div class="s">across ${R.S.threats.boundaries.length} trust boundaries</div></div>
        <div class="card kpi"><div class="l">Proven by a test</div><div class="v" style="color:var(--green)">${count("passed")}</div></div>
        <div class="card kpi"><div class="l">Not tested yet</div><div class="v" style="color:var(--amber)">${count("untested") + count("missing")}</div><div class="s">the work list</div></div>
        <div class="card kpi"><div class="l">Failing</div><div class="v" style="color:${count("failed") ? "var(--red)" : "inherit"}">${count("failed")}</div></div></div>
      <p class="muted small">Each threat names the control that should stop it and the tests that prove it does. Source: crissp/testsuite/threats.json.</p>
      ${R.S.threats.boundaries.map(boundary).join("")}`;
  }

  T.tabs.threats = { draw };
})();
