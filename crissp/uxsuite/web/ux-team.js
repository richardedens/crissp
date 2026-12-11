/* The Team and Rules tabs (E7-F1-01, E7-F2-01): every persona and rule is a file of the project's own
   (crissp/uxsuite/personas/, rules/); these forms add, change, switch off and remove them. */
(() => {
  const ux = window.UX, { esc, badge } = window.Look;
  const field = (label, name, value, extra = "") => `<label class="field"><span>${label}</span><input type="text" name="${name}" value="${esc(value ?? "")}" ${extra}></label>`;
  const area = (label, name, value, hint = "") => `<label class="field"><span>${label}${hint ? `<span class="hint muted small">${hint}</span>` : ""}</span><textarea name="${name}">${esc(value ?? "")}</textarea></label>`;
  const choose = (label, name, value, options) => `<label class="field"><span>${label}</span><select name="${name}">${options.map(o => `<option ${o === value ? "selected" : ""}>${o}</option>`).join("")}</select></label>`;
  const tick = (label, name, value) => `<label class="chk"><input type="checkbox" name="${name}" ${value ? "checked" : ""}> ${label}</label>`;
  const onOff = (kind, id, on) => `<button class="ghost small" data-toggle="${kind}" data-id="${esc(id)}">${on ? "Switch off" : "Switch on"}</button>
        <button class="ghost small" data-remove="${kind}" data-id="${esc(id)}">Remove</button>`;

  const NO_PERSONA = { key: "", name: "", role: "", device: "desktop", moderator: false, on: true, brief: "", jobs: [] };
  function personaForm(given) {
    const p = given || NO_PERSONA;
    return `<form class="card edit" data-form="persona" data-key="${esc(p.key)}"><h3>${given ? "Edit " + esc(p.name) : "A new persona"}</h3>
      ${field("Name", "name", p.name, "required")}${field("Who they are (one line)", "role", p.role, "required")}
      ${choose("Device", "device", p.device, ["desktop", "mobile", "both"])}
      ${area("Brief", "brief", p.brief, "how they look at a screen, in their own voice")}
      ${area("Jobs", "jobs", p.jobs.join("\n"), "one per line: what they come to do")}
      <div class="row">${tick("Takes part", "on", p.on)}${tick("Moderates", "moderator", p.moderator)}</div>
      <div class="row"><button class="primary">Save</button><a href="#team">Cancel</a></div></form>`;
  }
  const personaCard = p => `<article class="card persona ${p.on ? "" : "off"}"><div class="row"><h3>${esc(p.name)}</h3>${p.moderator ? badge("area", "moderator") : ""}${badge("ver", p.device)}${p.on ? "" : badge("missing", "off")}</div>
      <div class="small muted">${esc(p.role)}</div><p class="small">${esc(p.brief)}</p>
      ${p.jobs.length ? `<div class="label">Jobs</div><ul class="small">${p.jobs.map(j => `<li>${esc(j)}</li>`).join("")}</ul>` : ""}
      <div class="row"><a href="#team?edit=${encodeURIComponent(p.key)}">Edit</a>
        ${onOff("persona", p.key, p.on)}</div></article>`;

  ux.tabs.team = () => {
    const where = ux.S.personas_from === "files" ? "<code>crissp/uxsuite/personas/</code>, one file each"
      : "<code>crissp/uxsuite/team.json</code> for now: the first change here moves them to <code>crissp/uxsuite/personas/</code>, one file each";
    const e = ux.query.get("edit");
    return `<div class="toolbar"><button class="primary" data-goto="team?edit=new">Add a persona</button><span class="small muted">The team lives in ${where}.</span></div>
      ${e === "new" ? personaForm(null) : ""}
      <div class="walks-list">${ux.S.personas.map(p => (e === p.key ? personaForm(p) : personaCard(p))).join("")}</div>`;
  };

  const NO_RULE = { id: "", title: "", severity: "should", on: true, text: "" };
  function ruleForm(given) {
    const r = given || NO_RULE;
    return `<form class="card edit" data-form="rule" data-key="${esc(r.id)}"><h3>${given ? "Edit " + esc(r.title) : "A new rule"}</h3>
      ${field("Title", "title", r.title, "required")}${choose("Weight", "severity", r.severity, ["must", "should", "could"])}
      ${area("What it asks", "text", r.text, "in plain words, as the team should judge it")}
      <div class="row">${tick("Holds", "on", r.on)}</div>
      <fieldset class="measures"><legend>Measured by the browser at every shoot</legend><div class="row">${ux.MEASURES.map(([m, l]) => tick(l, "m:" + m, (r.measure || []).includes(m))).join("")}</div></fieldset>
      <div class="row"><button class="primary">Save</button><a href="#rules">Cancel</a></div></form>`;
  }
  const proposedCard = p => `<article class="card rule proposed"><div class="row">${badge("area", "proposed")}${badge(p.severity, p.severity)}<h3>${esc(p.title)}</h3></div>
        <p class="small">${esc(p.text)}</p><p class="small muted">You agreed with this on ${p.walks.length} screens: ${p.walks.map(x => esc(ux.walkOf(x)?.title || x)).join(", ")}.</p>
        ${ux.verdictButtons(p.id, [["approve", "Make it a rule"], ["reject", "Reject…"]])}</article>`;
  const yourVerdict = r => { const v = ux.S.verdicts["rule/" + r.id]; return v ? `<p class="small muted">Your verdict on all its advice: ${esc(v.verdict)}</p>` : ""; };
  const ruleCard = r => `<article class="card rule ${r.on ? "" : "off"}"><div class="row">${badge(r.severity, r.severity)}<h3>${esc(r.title)}</h3><code class="small muted">${esc(r.id)}</code>${r.on ? "" : badge("missing", "off")}</div>
        <p class="small">${esc(r.text)}</p>
        ${yourVerdict(r)}
        ${(r.measure || []).length ? `<div class="row small"><span class="muted">Measured by the browser:</span>${r.measure.map(m => badge("ver", ux.measureName(m))).join("")}</div>` : ""}
        <div class="row"><a href="#rules?edit=${encodeURIComponent(r.id)}">Edit</a>
          ${onOff("rule", r.id, r.on)}</div></article>`;

  ux.tabs.rules = () => {
    const e = ux.query.get("edit");
    return `<div class="toolbar"><button class="primary" data-goto="rules?edit=new">Add a rule</button><span class="small muted">Every round judges by the rules that hold, and every design follows them. They live in <code>crissp/uxsuite/rules/</code>, one file each${ux.S.rules_from === "PRINCIPLES.md" ? " (the first change moves them out of PRINCIPLES.md)" : ""}.</span></div>
      ${e === "new" ? ruleForm(null) : ""}
      ${ux.S.proposed.map(proposedCard).join("")}
      ${ux.S.rules.map(r => (e === r.id ? ruleForm(r) : ruleCard(r))).join("") || '<div class="card">No rules yet: add the first one.</div>'}`;
  };
})();
