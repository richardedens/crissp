/* The Jobs tab, discovery (E7-F3-02): every persona tries their jobs on the mapped screens: done, hard or impossible,
   and where they gave up. What cannot be done becomes a need; an approved need is a design request (a walk with a
   brief) whose first design starts at once. */
(() => {
  const ux = window.UX, { esc, badge } = window.Look;
  const JOB = { done: "passed", hard: "missing", impossible: "failed" };
  const screenChip = k => `<a class="chip" href="#map" title="On the map">${esc(k)}</a>`;

  const top = map => `<div class="toolbar"><button class="primary" data-request="discovery" data-walk="product" ${map ? "" : "disabled"}>Ask for a discovery round</button>
      <span class="small muted">${map ? `Every persona tries their own jobs on the ${map.screens.length} mapped screens. A run costs tokens.` : "Map the product first: <code>crissp ux --map</code>."}</span></div>`;

  const gaveUp = j => (j.gave_up_at ? ` <span class="gave-up">gave up at ${screenChip(j.gave_up_at)}</span>` : "");
  const jobRow = j => `<tr>
            <td>${badge(JOB[j.verdict] || "missing", j.verdict)}</td><td><b>${esc(j.job)}</b>${j.inferred ? ' <span class="small muted">(inferred)</span>' : ""}${j.why ? `<div class="small muted">${esc(j.why)}</div>` : ""}</td>
            <td class="small">${(j.screens || []).map(screenChip).join(" → ")}${gaveUp(j)}</td></tr>`;
  const jobsOf = (res, k) => `<div class="jobs-of">${ux.who(k)}<span class="small muted">${esc(ux.persona(k).role)}</span>
          <table class="jobs"><tbody>${res.jobs.filter(j => j.persona === k).map(jobRow).join("")}</tbody></table></div>`;

  const approved = held => held?.verdict === "approve";
  const heldBadge = held => (held ? badge(approved(held) ? "passed" : "failed", approved(held) ? "design requested" : "rejected") : "");
  const whom = n => (n.personas || []).map(ux.name).map(esc).join(", ") || "the team";
  const also = (list, text) => ((list || []).length ? text(list) : "");
  const designsOf = walk => (walk ? `<p class="small"><a href="#proposals?walk=${encodeURIComponent(walk.id)}">Its designs ${walk.proposals.length ? `(${walk.proposals.length})` : "(starting)"} →</a></p>` : "");
  function need(d, n, ni) {
    const id = d.needs[ni].id, held = d.needs[ni].verdict, walk = ux.S.walks.find(w => w.need === id);
    return `<div class="advice ${approved(held) ? "could" : "must"}"><div class="row"><b>${esc(n.title)}</b>${heldBadge(held)}</div>
            <p>${esc(n.detail)}</p>
            <p class="small">For ${whom(n)}${also(n.jobs, js => ` · ${js.map(esc).join("; ")}`)}${also(n.screens, ss => ` · fits at ${ss.map(screenChip).join(" ")}`)}</p>
            ${designsOf(walk)}
            ${ux.verdictButtons(id, [["approve", "Approve: ask for a design"], ["reject", "Reject"]])}</div>`;
  }

  function body(d, res) {
    const jobs = res.jobs || [];
    const count = v => jobs.filter(j => j.verdict === v).length;
    const people = [...new Set(jobs.map(j => j.persona))];
    return `<p>${esc(res.summary)}</p>
        <div class="row">${["done", "hard", "impossible"].map(v => badge(JOB[v], `${count(v)} ${v}`)).join("")}</div>
        <div class="label">The job map</div>
        ${people.map(k => jobsOf(res, k)).join("")}
        <div class="label">What is missing: the needs</div>
        ${(res.needs || []).map((n, ni) => need(d, n, ni)).join("") || '<p class="small muted">Nothing is missing: every job can be done.</p>'}`;
  }

  /* the newest round open, the older ones folded */
  function discovery(d, i) {
    if (!d.result) return `<div class="card walk">Discovery ${d.version} ${ux.phase(d.status)} <span class="small muted">${esc(d.status.note || "")}</span></div>`;
    const at = esc(ux.minute(d.request?.at));
    if (i === 0) return `<article class="card walk"><header><h3>Discovery ${d.version}</h3>${ux.phase(d.status)}<span class="small muted">${at}</span></header>${body(d, d.result)}</article>`;
    return `<details class="card walk"><summary>Discovery ${d.version} · ${at}</summary>${body(d, d.result)}</details>`;
  }

  ux.tabs.jobs = () => top(ux.S.map) + ([...(ux.S.discovery || [])].reverse().map(discovery).join("") || '<div class="card">No discovery round yet.</div>');
})();
