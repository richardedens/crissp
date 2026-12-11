/* The Tests dashboard's Backlog tab, above the board: how it moved (E3-F2-01, lib/movement.py: since when a PBI stands
   where it stands, and the newest moves), and what waits for the product owner and what was noticed (F-32: the open
   decisions and the findings, from crissp/backlog/DECISIONS.md and FINDINGS.md). */
(() => {
  const T = window.Tests, R = T.run;
  if (!R?.B) return;
  const { esc, md, only } = T.kit;
  const B = R.B;
  const SPANS = [[1, () => "just now"], [60, m => `${m} min`], [48 * 60, m => `${Math.round(m / 60)} h`], [Infinity, m => `${Math.round(m / 1440)} d`]];
  const CLOSED = /^(fixed|closed|done|answered)\b/i;  // a finding closed with a fix

  function ago(iso) {
    if (!iso) return "";
    const m = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 60000));
    const [, say] = SPANS.find(([below]) => m < below) ?? SPANS.at(-1);  // a date it cannot read: the last span
    return say(m);
  }
  const when = iso => (iso ? new Date(iso).toLocaleString([], { dateStyle: "medium", timeStyle: "short" }) : "");
  const moveWhere = m => (m.commit ? `<code title="${esc(m.subject)}">${esc(m.commit)}</code>` : `<b class="st-review">not committed</b>`);
  const step = m => `<span class="st-${esc(m.from || "todo")}">${esc(m.from || "new")}</span> → <span class="st-${esc(m.to)}">${esc(m.to)}</span>`;

  function moved() {
    const rows = (B.recent || []).map(m => `<li><span class="mwhen" title="${esc(when(m.at))}">${ago(m.at)}${ago(m.at) === "just now" ? "" : " ago"}</span>
      <code>${esc(m.id)}</code> <span class="mtitle">${esc(m.title)}</span> <span class="mstep">${step(m)}</span> ${moveWhere(m)}</li>`).join("");
    return only(rows, () => `<details class="card moved" open><summary><b>Moved recently</b> <span class="muted small">newest first, from git and what is not committed yet</span></summary>
      <ul class="moves">${rows}</ul></details>`);
  }

  function decisions() {
    const open = B.decisions || [];
    return only(open.length, () => `<details class="card moved" open><summary><b>Open decisions</b> <span class="n">${open.length}</span> <span class="muted small">for the product owner to take</span></summary>
      <table class="notes"><thead><tr><th style="width:7%">#</th><th style="width:38%">Question</th><th>Options</th><th style="width:22%">Recommendation</th></tr></thead><tbody>
      ${open.map(d => `<tr><td><code>${esc(d.id)}</code></td><td>${md(d.question)}</td><td class="small">${md(d.options)}</td><td class="small">${md(d.recommendation)}</td></tr>`).join("")}</tbody></table></details>`);
  }

  function findings() {
    const all = [...(B.findings || [])].reverse();  // newest first
    const left = all.filter(f => !CLOSED.test(f.goes_to)).length;
    return only(all.length, () => `<details class="card moved"${left || all.length <= 12 ? " open" : ""}><summary><b>Findings</b> <span class="n">${all.length}</span> <span class="muted small">${left} not fixed yet · newest first, from ${esc(all[0].file)}; what each goes to on the right</span></summary>
      <table class="notes"><thead><tr><th style="width:7%">#</th><th style="width:18%">Seen</th><th>Observation</th><th style="width:22%">Goes to</th></tr></thead><tbody>
      ${all.map(f => `<tr><td><code>${esc(f.id)}</code></td><td class="small muted">${esc(f.seen)}</td><td class="small">${md(f.observation)}</td><td class="small">${md(f.goes_to)}</td></tr>`).join("")}</tbody></table></details>`);
  }

  T.moves = { ago, when, step, moveWhere, notes: () => decisions() + findings() + moved() };
})();
