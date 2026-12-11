/* The Review tab's items and its verdict bar (E7-F4-01, E7-F4-02): the open screen's items to decide, each with the
   verdict that holds on it, and one bar that stays in its place: 1 2 3 give the verdict, s switches what it holds for. */
(() => {
  const ux = window.UX, { esc, badge } = window.Look;
  const OPTIONS = { advice: [["agree", "Agree"], ["disagree", "Disagree…"], ["later", "Later"]],
    design: [["approve", "Approve"], ["redo", "Again, with…"], ["reject", "Reject…"]], built: [["accept", "Accept"], ["send-back", "Not good…"]] };
  const VERDICT_TONES = { agree: "passed", approve: "passed", accept: "passed", later: "missing" };

  function verdictOf(x) {
    const v = ux.S.verdicts[x.id], held = ux.S.held[x.id];
    if (v) return badge(VERDICT_TONES[v.verdict] || "failed", v.verdict);
    return held ? `<span class="small muted">${esc(held.verdict)} · by ${esc(held.by.replace("/", " "))}</span>` : "";
  }
  const detail = x => `<span class="small">${esc(x.a.detail || "")}${x.a.rule ? ` · rule <code>${esc(x.a.rule)}</code>` : ""}</span>`;
  const item = (w, x, k, open) => `<li class="${open ? "on" : ""} ${x.a ? esc(x.a.priority) : ""}"><a href="#review?walk=${encodeURIComponent(w.id)}&i=${k}">
              <span class="row">${x.a ? badge(x.a.priority, x.a.priority) : badge("area", x.kind === "design" ? "design" : "built")}<b>${esc(x.title)}</b>${verdictOf(x)}</span>
              ${open && x.a ? detail(x) : ""}</a></li>`;
  const itemList = (w, items, i) => `<ol class="items">${items.map((x, k) => item(w, x, k, k === i)).join("") || '<li class="small muted">Nothing to decide on this screen yet.</li>'}</ol>`;

  /* Decide once (E7-F4-02): the verdict on a piece of advice can go to its screen, its area or its rule instead, and
     then holds for every piece of advice under it without a verdict of its own (s switches). */
  function scopesOf(w, sc, it) {
    if (it?.kind !== "advice") return [["", "", it?.id]];
    const scopes = [["", "This advice", it.id], ["screen", "Its screen", `screen/${w.id}`], ["area", "Its area", `area/${sc.area}`]];
    return it.a.rule ? scopes.concat([["rule", `Rule ${it.a.rule}`, `rule/${it.a.rule}`]]) : scopes;
  }
  const scopeButtons = (scopes, scope) => (scopes.length > 1 ? `<span class="seg" role="group" aria-label="The verdict holds for (s)">${scopes.map(([k, l]) => `<button class="ghost small" data-scope="${k}" aria-pressed="${k === scope[0]}">${esc(l)}</button>`).join("")}</span>` : "");
  function decide(st, scopes) {
    const { items, i, item: it } = st;
    if (!it) return `<span class="what muted">Nothing to decide here.</span>`;
    const scope = scopes.find(x => x[0] === (ux.query.get("scope") || "")) || scopes[0], held = ux.S.verdicts[scope[2]];
    return `<span class="what"><b>${i + 1}/${items.length}</b> ${esc(it.title)}${held ? ` · now: ${esc(held.verdict)}` : ""}</span>
          ${scopeButtons(scopes, scope)}
          <span class="keys">${OPTIONS[it.kind].map(([v, l], k) => `<button class="${k ? "ghost" : "primary"}" data-verdict="${v}" data-id="${esc(scope[2])}" data-key-n="${k + 1}" aria-pressed="${held?.verdict === v}"><kbd>${k + 1}</kbd> ${l}</button>`).join("")}</span>`;
  }
  function verdictBar(st) {
    const scopes = scopesOf(st.w, st.sc, st.item);
    return `<div class="verdict-bar" role="region" aria-label="Your verdict">
        ${decide(st, scopes)}
        <span class="small muted nav">← → screen · ↑ ↓ item${scopes.length > 1 ? " · s for" : ""}</span></div>`;
  }

  ux.reviewBar = { items: itemList, bar: verdictBar };
})();
