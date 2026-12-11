/* What a click does: one handler per kind of button, found by its data attribute, the first that matches wins.
   The writes (a request, a switch, a removal) are in ux-writes.js, a verdict in ux-verdict.js. */
(() => {
  const ux = window.UX;

  /* the viewer opens a map screen's shot, a walk's shot, or a design next to the walk's own shot */
  const VIEWS = {
    map(vw) {
      const sc = ux.S.map.screens.find(x => x.key === vw.dataset.key), s = sc.shots[Number(vw.dataset.i)];
      ux.viewer.open({ title: `${sc.title} · ${sc.key} · ${s.device}, ${s.source === "test" ? "E2E test" : s.source}`, before: s, after: null, mode: "before" });
    },
    shot(vw) {
      const w = ux.walkOf(vw.dataset.walk), s = w.shots.find(x => x.device === vw.dataset.device && String(x.n) === vw.dataset.n);
      ux.viewer.open({ title: `${w.title} · ${s.device} ${s.n} · ${s.title}`, before: s, after: null, mode: "before" });
    },
    design(vw) {
      const w = ux.walkOf(vw.dataset.walk), p = w.proposals.find(x => x.key === vw.dataset.key);
      const s = (w.shots || []).find(x => x.device === vw.dataset.device && x.url) || null;
      ux.viewer.open({ title: `${w.title} · design ${p.version}${p.result?.title ? ": " + p.result.title : ""}`, before: s, after: p.mockup,
                       mode: s ? vw.dataset.mode : "after" });
    },
  };

  function scope(sp) {
    if (sp.dataset.scope) ux.query.set("scope", sp.dataset.scope); else ux.query.delete("scope");
    history.replaceState(null, "", "#review?" + ux.query);
    ux.render();
  }
  const CLICKS = [
    ["[data-device]:not([data-view])", dv => { ux.query.set("device", dv.dataset.device); ux.render(); }],  // Before on the laptop or the phone
    ["[data-view]", vw => (VIEWS[vw.dataset.view] || VIEWS.design)(vw)],
    ["[data-scope]", scope],
    ["[data-mode-to]", mt => ux.viewer.mode(mt.dataset.modeTo)],
    ["[data-zoom]", zm => ux.viewer.zoom(zm.dataset.zoom)],
    ["[data-goto]", go => { location.hash = go.dataset.goto; }],
    ["[data-tab]", t => { location.hash = t.dataset.tab; }],
    ["[data-request]", el => ux.writes.request(el)],
    ["[data-toggle]", el => ux.writes.toggle(el)],
    ["[data-remove]", el => ux.writes.remove(el)],
    ["[data-verdict]", v => ux.verdict(v)],
  ];
  document.addEventListener("click", e => {
    for (const [selector, act] of CLICKS) {
      const el = e.target.closest(selector);
      if (el) return act(el);
    }
  });
})();
