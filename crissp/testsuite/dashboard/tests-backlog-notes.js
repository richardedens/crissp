/* The Tests dashboard's Backlog tab, what was noticed and what waits for the product owner (F-32, E3-F4-01): the
   Findings sub-tab (every finding, the open ones first, with a search) and the Decisions sub-tab (the open decisions,
   then the decided ones), from crissp/backlog/FINDINGS.md and DECISIONS.md. */
(() => {
  const T = window.Tests, R = T.run;
  if (!R?.B) return;
  const { esc, md, only } = T.kit;
  const B = R.B, $ = sel => document.querySelector(sel);
  const CLOSED = /^(fixed|closed|done|answered)\b/i;  // a finding closed with a fix
  const open = f => !CLOSED.test(f.goes_to);
  const words = f => [f.id, f.seen, f.observation, f.goes_to].join(" ").toLowerCase();

  /* newest first, the open ones before the closed ones */
  function ordered() {
    const all = [...(B.findings || [])].reverse();
    return [...all.filter(open), ...all.filter(f => !open(f))];
  }

  const finding = f => `<tr><td><code>${esc(f.id)}</code></td><td class="small muted">${esc(f.seen)}</td><td class="small">${md(f.observation)}</td><td class="small">${md(f.goes_to)}</td></tr>`;

  function drawFindings(query) {
    const all = B.findings || [], left = all.filter(open).length, q = new URLSearchParams(query).get("q") || "";
    return `<div class="card moved"><p><b>Findings</b> <span class="n">${all.length}</span> <span class="muted small">${left} not fixed yet · the open ones first, newest first, from ${esc(all[0]?.file || "FINDINGS.md")}; what each goes to on the right</span></p>
      <div class="toolbar"><input type="search" id="fq" placeholder="Search findings…" value="${esc(q)}"></div>
      <table class="notes"><thead><tr><th style="width:7%">#</th><th style="width:18%">Seen</th><th>Observation</th><th style="width:22%">Goes to</th></tr></thead><tbody id="frows"></tbody></table></div>`;
  }

  function fillFindings() {
    const q = $("#fq").value.trim().toLowerCase();
    const rows = ordered().filter(f => !q || words(f).includes(q)).map(finding).join("");
    $("#frows").innerHTML = rows || '<tr><td colspan="4" class="muted">Nothing matches.</td></tr>';
  }

  function openDecisions() {
    const asked = B.decisions || [];
    return only(asked.length, () => `<details class="card moved" open><summary><b>Open decisions</b> <span class="n">${asked.length}</span> <span class="muted small">for the product owner to take</span></summary>
      <table class="notes"><thead><tr><th style="width:7%">#</th><th style="width:38%">Question</th><th>Options</th><th style="width:22%">Recommendation</th></tr></thead><tbody>
      ${asked.map(d => `<tr><td><code>${esc(d.id)}</code></td><td>${md(d.question)}</td><td class="small">${md(d.options)}</td><td class="small">${md(d.recommendation)}</td></tr>`).join("")}</tbody></table></details>`);
  }

  function decided() {
    const taken = B.decided || [];
    return only(taken.length, () => `<details class="card moved" open><summary><b>Decided</b> <span class="n">${taken.length}</span> <span class="muted small">what the product owner decided, from ${esc(taken[0].file)}</span></summary>
      <table class="notes"><thead><tr><th style="width:7%">#</th><th>Decision</th><th style="width:14%">Date</th></tr></thead><tbody>
      ${taken.map(d => `<tr><td><code>${esc(d.id)}</code></td><td class="small">${md(d.decision)}</td><td class="small muted">${esc(d.date)}</td></tr>`).join("")}</tbody></table></details>`);
  }

  T.notes = {
    findings: { draw: drawFindings, fill: () => { $("#fq").oninput = fillFindings; fillFindings(); } },
    decisions: { draw: () => openDecisions() + decided() || '<p class="muted">No decisions yet.</p>' },
  };
})();
