/* The Review tab drawn (E7-F4-01): how far the product is, the screens, the open screen's status on the way from seen
   to accepted, the shot with the findings pinned where they are next to the design, its items, and one verdict bar
   that stays in its place. What it shows is ux.review.state() (ux-review.js). */
(() => {
  const ux = window.UX, { esc, badge } = window.Look;
  const STEP_NAMES = { new: "new", seen: "seen", discussed: "discussed", decided: "decided", designed: "designed", approved: "approved", built: "built", accepted: "accepted" };
  const OPTIONS = { advice: [["agree", "Agree"], ["disagree", "Disagree…"], ["later", "Later"]],
    design: [["approve", "Approve"], ["redo", "Again, with…"], ["reject", "Reject…"]], built: [["accept", "Accept"], ["send-back", "Not good…"]] };
  const TONES = { accepted: "passed", new: "missing" }, VERDICT_TONES = { agree: "passed", approve: "passed", accept: "passed", later: "missing" };
  const WAITS = { you: "Waits for you: ", team: "Waits for the team: " };
  const step = st => badge(TONES[st] || "area", STEP_NAMES[st]);
  const isBuilt = sc => sc.status === "built" || sc.status === "accepted";

  function progress(R) {
    const bar = R.steps.filter(st => R.progress[st]).map(st => `<span class="seg-${esc(st)}" style="flex:${R.progress[st]}" title="${esc(STEP_NAMES[st])}: ${R.progress[st]}">${R.progress[st]} ${esc(STEP_NAMES[st])}</span>`).join("");
    return `<div class="progress card"><div class="row"><b>${R.progress.accepted} of ${R.total} screen(s) accepted</b><span class="small muted">${R.waiting} wait for you</span></div>
        <div class="progressbar" role="img" aria-label="${R.steps.map(st => `${R.progress[st]} ${st}`).join(", ")}" style="--total:${R.total || 1}">${bar}</div></div>`;
  }
  const screenLink = (x, on) => `<a href="#review?walk=${encodeURIComponent(x.walk)}" class="${on ? "on" : ""}" ${on ? 'aria-current="true"' : ""}>
          <span class="row">${step(x.status)}${x.waits === "you" ? badge("must", "you") : ""}${x.must ? `<span class="small muted">${x.must} must</span>` : ""}</span>
          <b>${esc(x.title)}</b><span class="small muted">${esc(x.next)}</span></a>`;
  const header = (R, sc) => `<header class="row"><h3>${esc(sc.title)}</h3>${step(sc.status)}${badge("ver", sc.area)}<span class="small muted">${WAITS[sc.waits] || ""}${esc(sc.next)}</span></header>
          <ol class="steps">${R.steps.slice(1).map(st => `<li class="${R.steps.indexOf(st) <= sc.step ? "done" : ""}">${esc(STEP_NAMES[st])}</li>`).join("")}</ol>`;

  /* the shot the open item points at, else one on its device, else the first */
  function shotFor(w, item) {
    const ref = item?.a?.shot, device = ref ? ref.split(" ")[0] : null, shown = w.shots.filter(x => x.url);
    return shown.find(x => (ref ? `${x.device} ${x.n}` === ref : true)) || shown.find(x => x.device === device) || shown[0];
  }
  const pin = (x, k, size) => `<span class="mark pin ${esc(x.a.priority)}" title="${esc(x.title)}" style="${ux.place(x.a.where, size)}"><b>${k + 1}</b></span>`;
  function pinned(shot, items) {
    if (!shot) return '<div class="frame none small muted">No screenshot yet.</div>';
    const size = ux.sizeOf(shot.device), ref = `${shot.device} ${shot.n}`;
    const pins = items.map((x, k) => ({ x, k })).filter(({ x }) => x.a && x.a.where && x.a.shot === ref).map(({ x, k }) => pin(x, k, size)).join("");
    return `<div class="marked"><img src="${esc(shot.url)}" alt="${esc(shot.title)}">${pins}${ux.marks(shot).replace(/<b>(\d+)<\/b>/g, "<b>m$1</b>")}</div>`;
  }
  const noDesign = (w, sc) => `<div class="frame none small muted">${sc.status === "decided" ? `<button class="ghost" data-request="proposal" data-walk="${esc(w.id)}">Ask for a design</button>` : "Once the advice is decided, ask the team for a design."}</div>`;
  const design = (w, p, shot) => `<div class="frame fit"><iframe sandbox="allow-scripts" src="${esc(p.mockup)}" title="After: design ${p.version}" tabindex="-1"></iframe>
                <button class="cover" data-view="design" data-walk="${esc(w.id)}" data-key="${esc(p.key)}" data-device="${esc(shot?.device || "")}" data-mode="both" aria-label="Enlarge before and after"></button></div>`;
  function compare(w, sc, items, shot) {
    const p = w.proposals.find(x => x.key === sc.design);
    return `<div class="compare">
            <figure class="pane"><figcaption><b>${isBuilt(sc) ? "Built" : "Before"}</b> · ${shot ? esc(`${shot.device} ${shot.n} · ${shot.title}`) : "what people see now"}</figcaption>${pinned(shot, items)}${shot ? ux.markList(shot) : ""}</figure>
            <figure class="pane"><figcaption><b>After</b> · ${p ? "design " + p.version : "no design yet"}</figcaption>
              ${p?.mockup ? design(w, p, shot) : noDesign(w, sc)}</figure>
          </div>`;
  }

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

  ux.tabs.review = () => {
    if (!ux.S.review.screens.length) return '<div class="card">No walks yet: add one to <code>crissp/uxsuite/walks/</code>.</div>';
    const st = ux.review.state(), { R, screens, at, sc, w, items, i } = st, shot = shotFor(w, st.item);
    return `${progress(R)}
      <div class="review">
        <nav class="review-list" aria-label="Screens">${screens.map((x, k) => screenLink(x, k === at)).join("")}</nav>
        <section class="review-main">
          ${header(R, sc)}
          ${compare(w, sc, items, shot)}
          ${itemList(w, items, i)}
        </section>
      </div>
      ${verdictBar(st)}`;
  };
})();
