/* The Rounds & advice tab: what the team looked at, then every round of a walk, newest first: the scores, the debate,
   where they agreed and disagreed, and the advice, each with its verdict buttons. */
(() => {
  const ux = window.UX, { esc, badge } = window.Look;
  const some = (list, text) => ((list || []).length ? text(list) : "");

  const scores = res => `<div class="scores"><span class="score">average <b>${ux.avg(res.scores)}</b></span>${Object.entries(res.scores || {}).map(([k, v]) => `<span class="score">${esc(ux.name(k))} <b>${esc(v)}</b></span>`).join("")}</div>`;
  const consensus = res => some(res.consensus, list => `<details><summary>Everyone agreed (${list.length})</summary><ul>${list.map(c => `<li>${esc(c)}</li>`).join("")}</ul></details>`);
  const dispute = d => `<p><b>${esc(d.topic)}</b></p><ul>${(d.positions || []).map(x => `<li>${esc(ux.name(x.persona))}: ${esc(x.position)}</li>`).join("")}</ul>`;
  const disputes = res => some(res.disputes, list => `<details><summary>Where they disagree (${list.length})</summary>${list.map(dispute).join("")}</details>`);

  const askedBy = (w, a) => `Asked by ${(a.personas || []).map(ux.name).map(esc).join(", ") || "the team"}${a.shot ? ` · ${ux.shotRef(w, a.shot)}` : ""}${a.rule ? ` · rule <code>${esc(a.rule)}</code>` : ""}`;
  const advice = (w, r, a, i) => `<div class="advice ${esc(a.priority)}">
            <div class="row">${badge(a.priority, a.priority)}${a.effort ? badge("ver", a.effort) : ""}<b>${esc(a.title)}</b></div>
            <p>${esc(a.detail)}</p><p class="small">${askedBy(w, a)}</p>
            ${ux.verdictButtons(`${w.id}/r${r.version}/a${i}`, [["agree", "Agree"], ["disagree", "Disagree"], ["later", "Later"]])}</div>`;

  function round(w, r) {
    const res = r.result;
    if (!res) return `<div class="card walk">Round ${r.version} ${ux.phase(r.status)} <span class="small muted">${esc(r.status.note || "")}</span>${ux.debateOf(w, r)}</div>`;
    return `<article class="card walk"><header><h3>Round ${r.version}</h3>${ux.phase(r.status)}<span class="small muted">${esc(r.request?.at || "")}</span></header>
          ${scores(res)}
          <p>${esc(res.summary)}</p>
          ${ux.debateOf(w, r)}
          ${consensus(res)}
          ${disputes(res)}
          <div class="label">Advice</div>${(res.advice || []).map((a, i) => advice(w, r, a, i)).join("") || '<p class="muted small">No advice.</p>'}</article>`;
  }

  ux.tabs.rounds = () => {
    const w = ux.walkOf(ux.query.get("walk"));
    if (!w) return '<div class="card">No walks yet.</div>';
    const list = [...w.rounds].reverse();
    return ux.walkPicker(w, "rounds") + `<div class="card" style="margin-bottom:14px"><div class="label">What the team looked at</div>${ux.shotsOf(w)}</div>` +
      (list.map(r => round(w, r)).join("") || '<div class="card">No round yet. <button class="ghost" data-request="round" data-walk="' + esc(w.id) + '">Ask for a round</button></div>');
  };
})();
