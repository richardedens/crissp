/* The review screen (E7-F4-01), what it decides on: one screen at a time, the ones that wait for you first, and on
   it the items to decide: the advice must first, the design, what was built. 1 2 3 give the verdict, ← → go to the
   previous or next screen, ↑ ↓ to the previous or next item, s switches what the verdict holds for. Everything can be
   done with the keyboard alone. The screen itself is drawn by ux-review-view.js. */
(() => {
  const ux = window.UX;
  const PRIORITY = { must: 0, should: 1, could: 2 };
  const rank = a => PRIORITY[a.priority] ?? 3;

  function adviceItems(w) {
    const r = ux.last(w.rounds.filter(x => x.result));
    if (!r) return [];
    return (r.result.advice || []).map((a, i) => ({ a, i })).sort((x, y) => rank(x.a) - rank(y.a) || x.i - y.i)
      .map(({ a, i }) => ({ kind: "advice", id: `${w.id}/r${r.version}/a${i}`, a, title: a.title }));
  }
  function designItems(w, sc) {
    const p = w.proposals.find(x => x.key === sc.design), items = [];
    if (p && p.result) items.push({ kind: "design", id: p.key, title: `Design ${p.version}${p.result.title ? ": " + p.result.title : ""}` });
    if (p && ["built", "accepted"].includes(sc.status)) items.push({ kind: "built", id: p.key + "/built", title: "What was built" });
    return items;
  }
  const decided = item => ux.S.verdicts[item.id] || ux.S.held[item.id];

  /* where the review is: the screen (?walk=), its items and the open item (?i=, else the first without a verdict) */
  function state() {
    const R = ux.S.review, screens = R.screens, query = ux.query;
    const at = Math.max(0, screens.findIndex(x => x.walk === query.get("walk")));
    const sc = screens[at], w = sc && ux.walkOf(sc.walk), items = sc ? [...adviceItems(w), ...designItems(w, sc)] : [];
    const i = query.has("i") ? Math.min(items.length - 1, Number(query.get("i"))) : Math.max(0, items.findIndex(x => !decided(x)));
    return { R, screens, at, sc, w, items, i, item: items[i] };
  }
  /* after a verdict, on to the next open item after this one (or the first open one) */
  function onToNext() {
    const { items, i } = state(), open = items.map((x, k) => k).filter(k => k !== i && !decided(items[k]));
    const to = open.find(k => k > i) ?? open[0];
    if (to === undefined) ux.query.delete("i"); else ux.query.set("i", to);
    history.replaceState(null, "", "#review?" + ux.query);
  }
  ux.review = { state, onToNext };

  const MOVES = {
    ArrowRight: ({ at, screens }) => at < screens.length - 1 && [at + 1],
    ArrowLeft: ({ at }) => at > 0 && [at - 1],
    ArrowDown: ({ at, i, items }) => i < items.length - 1 && [at, i + 1],
    ArrowUp: ({ at, i }) => i > 0 && [at, i - 1],
  };
  const go = (screens, k, n) => { location.hash = `review?walk=${encodeURIComponent(screens[k].walk)}${n === undefined ? "" : "&i=" + n}`; };
  const typing = e => e.target.closest("input, textarea, select") || e.metaKey || e.ctrlKey || e.altKey;
  const reviewing = e => ux.tab === "review" && ux.S && !ux.S.error && !document.querySelector("dialog[open]") && !typing(e);
  function pressVerdict(e) {
    const b = document.querySelector(`.verdict-bar [data-key-n="${e.key}"]`);
    if (b) { e.preventDefault(); b.click(); }
  }
  function nextScope() {
    const all = [...document.querySelectorAll(".verdict-bar [data-scope]")], k = all.findIndex(b => b.getAttribute("aria-pressed") === "true");
    if (all.length) all[(k + 1) % all.length].click();
  }
  document.addEventListener("keydown", e => {
    if (!reviewing(e)) return;
    if (/^[1-3]$/.test(e.key)) return pressVerdict(e);
    if (e.key === "s") return nextScope();
    const st = state(), to = MOVES[e.key] && MOVES[e.key](st);
    if (!to) return;
    e.preventDefault();
    go(st.screens, ...to);
  });
})();
