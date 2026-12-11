/* The Stages page (stages.html), what it draws: where the work is, the six stages in order with whose move it is, and
   per stage what is in it and how to ask Claude Code or Mistral Vibe to help with it (the command to start a session
   with it, or the sentence for a session already open). Pure: shared through window.Stages with stages.js. */
(() => {
  const St = (window.Stages = window.Stages || {});
  const ESCAPED = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
  const esc = v => String(v ?? "").replace(/[&<>"']/g, c => ESCAPED[c]);
  const STATUS = { setup: ["missing", "to set up"], work: ["area", "work to do"], yours: ["yours", "waits for you"], clear: ["passed", "clear"] };
  const MORE = 6;

  function badge(status) {
    const [tone, text] = STATUS[status] || ["ver", status];
    return `<span class="badge ${tone}">${esc(text)}</span>`;
  }

  function flow(d) {
    return `<ol class="flow" aria-label="The six stages">${d.stages.map((s, i) => `<li class="${s.key === d.current ? "on" : ""}">
      <a href="#${esc(s.key)}"${s.key === d.current ? ' aria-current="step"' : ""}><span class="n">${i + 1}</span><b>${esc(s.name)}</b>${badge(s.status)}</a></li>`).join("")}</ol>`;
  }

  /* what is in a stage, the first six and how many more */
  const items = s => s.items.slice(0, MORE).map(x => `<li>${esc(x)}</li>`).join("")
    + (s.items.length > MORE ? `<li class="muted">and ${s.items.length - MORE} more</li>` : "");
  const actions = s => s.actions.map(a => `<button class="ghost" data-kind="${esc(a.kind)}" data-walk="${esc(a.walk)}">${esc(a.label)}</button>`).join("");

  function stage(s, i, current) {
    const listed = items(s), started = actions(s);
    return `<article class="card stage${s.key === current ? " on" : ""}" id="${esc(s.key)}">
      <header><span class="n">${i + 1}</span><h3>${esc(s.name)}</h3>${badge(s.status)}${s.key === current ? '<span class="badge area here">the work is here</span>' : ""}</header>
      <p>${esc(s.summary)}</p>
      ${listed ? `<ul>${listed}</ul>` : ""}
      ${started ? `<div class="asks">${started}<span class="muted small">costs tokens: the UX team starts it now</span></div>` : ""}
      <div class="asks">
        <button class="primary" data-copy="${esc(s.claude)}" title="${esc(s.claude)}">Ask Claude</button>
        <button class="ghost" data-copy="${esc(s.vibe)}" title="${esc(s.vibe)}">Ask Vibe</button>
        <button class="ghost" data-copy="${esc(s.ask)}" title="for a session that is already open">Copy the sentence</button>
        <span class="copied" aria-live="polite"></span>
      </div>
      <p class="muted small">Copies <code>${esc(s.claude)}</code> for a terminal; in an open session say <code>${esc(s.ask)}</code>.</p>
      <details><summary>What Claude or Vibe then does</summary><p>${esc(s.prompt)}</p></details>
    </article>`;
  }

  St.page = (d, now) => `<section class="card now"><div><div class="muted small">The work is in</div><div class="big">${esc(now.name)}</div></div>
        <p>${esc(d.why)}</p></section>
      ${flow(d)}
      <section class="grid stages">${d.stages.map((s, i) => stage(s, i, d.current)).join("")}</section>`;
  St.esc = esc;
})();
