/* The debate (F-80): every persona's first look on their own device, then their answers to each other, round by
   round; it fills in live while the round runs (debate.json). A shot a persona points at opens enlarged. */
(() => {
  const ux = window.UX, { esc, badge } = window.Look;
  const SEVERITY = { blocker: "failed", major: "must" };
  const some = (list, text) => ((list || []).length ? text(list) : "");
  const plain = x => (typeof x === "string" ? x : JSON.stringify(x));

  const problem = (w, x) => `<div class="problem">${badge(SEVERITY[x.severity] || "could", x.severity || "minor")} <b>${esc(x.title)}</b> ${ux.shotRef(w, x.shot)}<p class="small">${esc(x.detail || "")}</p></div>`;
  const idea = i => `<li>${esc(typeof i === "string" ? i : i.title || JSON.stringify(i))}</li>`;
  const score = v => (typeof v.score === "number" ? `<span class="score big" title="Their score, 1 to 10">${v.score}</span>` : "");
  const look = (w, v) => `<article class="look">
        <header><span class="who-role">${ux.who(v.persona)} <span class="small muted">${esc(ux.persona(v.persona).role)}</span></span>${score(v)}</header>
        ${some(v.good, good => `<div class="label">Good</div><ul class="small">${good.map(g => `<li>${esc(g)}</li>`).join("")}</ul>`)}
        ${some(v.problems, problems => `<div class="label">Problems</div>${problems.map(x => problem(w, x)).join("")}`)}
        ${some(v.ideas, ideas => `<div class="label">Ideas</div><ul class="small">${ideas.map(idea).join("")}</ul>`)}
      </article>`;

  const disagrees = x => `<p class="small"><span class="tag no">disagrees</span> with ${x.with ? `<b>${esc(ux.persona(x.with).name)}</b>` : "the others"} on “${esc(x.point)}”: ${esc(x.why || "")}</p>`;
  const agreed = x => (typeof x === "string" ? x : `${x.with ? ux.persona(x.with).name + ": " : ""}${x.point || ""}`);
  const agrees = x => `<p class="small"><span class="tag yes">agrees</span> ${esc(agreed(x))}</p>`;
  const turned = x => `<p class="small"><span class="tag turn">changed their mind</span> ${esc(plain(x))}</p>`;
  const answer = a => `<div class="answer">
        <div class="row">${ux.who(a.persona)}</div>
        ${(a.disagree || []).map(disagrees).join("")}
        ${(a.agree || []).map(agrees).join("")}
        ${(a.changed_my_mind || []).map(turned).join("")}
      </div>`;
  function answers(rebuttals) {
    const rounds = {};
    rebuttals.forEach(a => { (rounds[a.round || 1] = rounds[a.round || 1] || []).push(a); });
    return Object.keys(rounds).sort((a, b) => a - b).map(n => `<div class="label">Answers, round ${esc(n)}</div>` + rounds[n].map(answer).join("")).join("");
  }

  ux.debateOf = (w, r) => {
    const d = r.debate;
    if (!d) return r.status?.phase === "done" ? "" : '<p class="small muted">The debate appears here as the team writes it.</p>';
    const said = answers(d.rebuttals || []);
    return `<details class="debate" open><summary>The debate: ${(d.reviews || []).length} first look(s), ${(d.rebuttals || []).length} answer(s)</summary>
      <div class="looks">${(d.reviews || []).map(v => look(w, v)).join("")}</div>${said ? `<div class="answers">${said}</div>` : ""}</details>`;
  };
})();
