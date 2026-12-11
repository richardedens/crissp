/* The Review tab drawn (E7-F4-01): how far the product is, the screens, the open screen's status on the way from seen
   to accepted, the shot with the findings pinned where they are next to the design; then its items and the verdict
   bar (ux-review-bar.js). What it shows is ux.review.state() (ux-review.js). */
(() => {
  const ux = window.UX, { esc, badge } = window.Look;
  const STEP_NAMES = { new: "new", seen: "seen", discussed: "discussed", decided: "decided", designed: "designed", approved: "approved", built: "built", accepted: "accepted" };
  const TONES = { accepted: "passed", new: "missing" };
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

  ux.tabs.review = () => {
    if (!ux.S.review.screens.length) return '<div class="card">No walks yet: add one to <code>crissp/uxsuite/walks/</code>.</div>';
    const st = ux.review.state(), { R, screens, at, sc, w, items, i } = st, shot = shotFor(w, st.item);
    return `${progress(R)}
      <div class="review">
        <nav class="review-list" aria-label="Screens">${screens.map((x, k) => screenLink(x, k === at)).join("")}</nav>
        <section class="review-main">
          ${header(R, sc)}
          ${compare(w, sc, items, shot)}
          ${ux.reviewBar.items(w, items, i)}
        </section>
      </div>
      ${ux.reviewBar.bar(st)}`;
  };
})();
