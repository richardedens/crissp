/* The Designs tab: every design of a walk, newest first: before and after, what was built, the verdict buttons, the
   changes and open questions, and the moderator's check. */
(() => {
  const ux = window.UX, { esc, badge } = window.Look;
  const VERDICT = { approve: "passed", reject: "failed" }, CHECK = { ready: "passed", "not-ready": "failed" };
  const toneOf = (tones, verdict) => tones[verdict] || "missing";
  const some = (list, text) => ((list || []).length ? text(list) : "");

  /* The moderator's word on a design (check.json, F-11): its verdict, what it found and whether the designer fixed it,
     and what still stands. A finished design without one says so instead of looking complete. */
  const found = x => `<li>${badge(x.severity || "should", x.severity || "should")} ${esc(x.what)} <span class="small muted">${x.fixed ? "fixed" : "still open"}</span></li>`;
  function moderatorCheck(p) {
    const c = p.check;
    if (!c) return p.status?.phase === "done" ? '<p class="small muted">The moderator wrote no check of this design.</p>' : "";
    return `<div class="label">The moderator's check${c.moderator ? " (" + esc(c.moderator) + ")" : ""} ${badge(toneOf(CHECK, c.verdict), c.verdict || "?")}</div>
      ${c.summary ? `<p>${esc(c.summary)}</p>` : ""}
      ${some(c.found, list => `<ul>${list.map(found).join("")}</ul>`)}
      ${some(c.remaining, list => `<div class="label">Still stands</div><ul>${list.map(x => `<li>${esc(x)}</li>`).join("")}</ul>`)}`;
  }

  const header = (p, res) => `<header><h3>Design ${p.version}${res?.title ? ": " + esc(res.title) : ""}</h3>${ux.phase(p.status)}
            ${p.verdict ? badge(toneOf(VERDICT, p.verdict.verdict), p.verdict.verdict) : ""}
            ${p.pbi ? `<a href="../dashboard/#board?q=${encodeURIComponent(p.pbi)}">${badge("area", p.pbi)} on the board</a>` : ""}</header>`;
  const decide = p => `<div class="decide">${ux.verdictButtons(p.key, [["approve", "Approve"], ["approve-remark", "Approve with a remark…"], ["redo", "Again, with…"], ["reject", "Reject"]])}<span class="small muted">Approve makes it a backlog item (a remark goes with it); Again asks the designer for the next version.</span></div>`;
  const change = c => `<li>${badge(c.priority || "should", c.priority || "should")} ${esc(c.what)} <span class="small muted">${esc(c.why)}</span></li>`;
  const outcome = (p, res) => `<p>${esc(res.summary)}</p>${some(res.changes, list => `<ol>${list.map(change).join("")}</ol>`)}
            ${some(res.open_questions, list => `<div class="label">Open questions</div><ul>${list.map(q => `<li>${esc(q)}</li>`).join("")}</ul>`)}
            ${moderatorCheck(p)}`;

  function design(w, p) {
    const res = p.result;
    return `<article class="card walk" id="p-${esc(p.key)}">${header(p, res)}
          ${p.mockup && !ux.rebuilt(w, p) ? ux.compare(w, p) : ""}
          ${p.verdict?.verdict === "approve" ? ux.builtOf(w, p) : ""}
          ${res ? decide(p) : ""}
          ${p.request?.focus ? `<p class="small muted">Focus: ${esc(p.request.focus)}</p>` : ""}
          ${res ? outcome(p, res) : `<p class="small muted">${esc(p.status.note || "")}</p>`}
</article>`;
  }

  ux.tabs.proposals = () => {
    const w = ux.walkOf(ux.query.get("walk"));
    if (!w) return '<div class="card">No walks yet.</div>';
    return ux.walkPicker(w, "proposals") + `<div class="toolbar"><button class="primary" data-request="proposal" data-walk="${esc(w.id)}">Ask for a design</button></div>` +
      ([...w.proposals].reverse().map(p => design(w, p)).join("") || '<div class="card">No design yet.</div>');
  };
})();
