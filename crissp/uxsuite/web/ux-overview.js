/* The Overview tab: the walks, the team, what waits and the verdicts, then one card per walk with its last round. */
(() => {
  const ux = window.UX, { esc, badge } = window.Look;

  function kpis(S) {
    const t = S.team;
    return `<div class="grid kpis" style="margin-bottom:14px">
        <div class="card kpi"><div class="l">Walks</div><div class="v">${S.walks.length}</div><div class="s">${esc(S.url)}</div></div>
        <div class="card kpi"><div class="l">The team</div><div class="v">${t.running.length}<span class="muted small"> / ${t.slots}</span></div><div class="s">${esc(t.text)}</div></div>
        <div class="card kpi"><div class="l">Waiting</div><div class="v">${S.queue.length}</div><div class="s">${S.queue.map(q => esc(q.kind + " " + q.walk)).join(" · ") || "nothing"}</div></div>
        <div class="card kpi"><div class="l">Verdicts</div><div class="v">${Object.keys(S.verdicts).length}</div><div class="s">yours, on advice and designs</div></div></div>`;
  }

  const stuck = w => (w.shots.some(s => s.error) ? ` · ${badge("failed", "stuck")}` : "");
  const latest = v => (v ? " " + ux.phase(v.status) : "");
  function lastRound(res) {
    if (!res) return '<p class="small muted">No round yet.</p>';
    const must = (res.advice || []).filter(a => a.priority === "must").length;
    return `<div class="row"><span class="score">average <b>${ux.avg(res.scores)}</b></span>${badge("must", must + " must")}</div><p class="small muted">${esc(res.summary)}</p>`;
  }
  const shootFirst = w => (w.shots.some(s => s.url) ? "" : `<span class="small muted">Shoot it first: <code>crissp/ux.sh --shoot ${esc(w.id)}</code></span>`);

  function walkCard(w) {
    const r = ux.last(w.rounds), p = ux.last(w.proposals);
    return `<article class="card walk"><header><h3>${esc(w.title)}</h3><code class="small muted">${esc(w.id)}</code></header>
          <div class="row small">${w.shots.filter(s => s.url).length} screenshot(s)${stuck(w)}
            · ${w.rounds.length} round(s)${latest(r)} · ${w.proposals.length} design(s)${latest(p)}</div>
          ${lastRound(r?.result)}
          <div class="row">${shootFirst(w)}
            <button class="ghost" data-request="round" data-walk="${esc(w.id)}">Ask for a round</button>
            <button class="ghost" data-request="proposal" data-walk="${esc(w.id)}">Ask for a design</button>
            <a href="#rounds?walk=${encodeURIComponent(w.id)}">Advice</a></div></article>`;
  }

  ux.tabs.overview = () => {
    const S = ux.S;
    return `${kpis(S)}
      ${S.about ? `<p class="muted">${esc(S.about)}</p>` : ""}
      <div class="walks-list">${S.walks.map(walkCard).join("") || '<div class="card">No walks yet: add one to <code>crissp/uxsuite/walks/</code>.</div>'}</div>`;
  };
})();
