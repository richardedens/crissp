/* The Tests dashboard's Backlog tab, how it moved (E3-F2-01, lib/movement.py): since when a PBI stands where it stands,
   and the newest moves, the Moves sub-tab. The board's cards use the same pieces. */
(() => {
  const T = window.Tests, R = T.run;
  if (!R?.B) return;
  const { esc, only } = T.kit;
  const B = R.B;
  const SPANS = [[1, () => "just now"], [60, m => `${m} min`], [48 * 60, m => `${Math.round(m / 60)} h`], [Infinity, m => `${Math.round(m / 1440)} d`]];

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

  const tab = { draw: () => moved() || '<p class="muted">Nothing moved yet.</p>' };
  T.moves = { ago, when, step, moveWhere, tab };
})();
