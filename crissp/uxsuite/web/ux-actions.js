/* What a click does: one handler per kind of button, found by its data attribute, the first that matches wins.
   Writes go to the API, say what happened in the top bar and load the state again. */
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
  async function request(r) {
    const focus = r.dataset.request === "proposal" ? await ux.ask("What should the design focus on?", "Leave it empty for the must-advice first.") : "";
    if (focus === null) return;
    try {
      const out = await ux.api("api/request", { kind: r.dataset.request, walk: r.dataset.walk, focus });
      ux.tell(out.started ? `Started: ${out.started.kind} ${out.started.version} of ${out.started.walk}` : `Queued as number ${out.queued}: ${out.why}`);
    } catch (err) { ux.tell(err.message); }
    return ux.load();
  }
  /* a persona or rule switched on or off; removed only by a second click */
  const KEY = { persona: "key", rule: "id" };
  const heldOf = (kind, id) => (kind === "persona" ? ux.S.personas.find(p => p.key === id) : ux.S.rules.find(r => r.id === id));
  async function toggle(el) {
    const kind = el.dataset.toggle, id = el.dataset.id, held = heldOf(kind, id);
    try {
      await ux.api(`api/${kind}`, { [kind]: { ...held, [KEY[kind]]: id, on: !held.on } });
      ux.tell(`${id} is ${held.on ? "off" : "on"} now`);
    } catch (err) { ux.tell(err.message); }
    return ux.load();
  }
  async function remove(el) {
    if (el.dataset.sure !== "yes") { el.dataset.sure = "yes"; el.textContent = "Remove: sure?"; return; }
    const kind = el.dataset.remove, id = el.dataset.id;
    try {
      await ux.api(`api/${kind}`, { remove: id });
      ux.tell(`Removed ${id}`);
    } catch (err) { ux.tell(err.message); }
    return ux.load();
  }

  const CLICKS = [
    ["[data-device]:not([data-view])", dv => { ux.query.set("device", dv.dataset.device); ux.render(); }],  // Before on the laptop or the phone
    ["[data-view]", vw => (VIEWS[vw.dataset.view] || VIEWS.design)(vw)],
    ["[data-scope]", scope],
    ["[data-mode-to]", mt => ux.viewer.mode(mt.dataset.modeTo)],
    ["[data-zoom]", zm => ux.viewer.zoom(zm.dataset.zoom)],
    ["[data-goto]", go => { location.hash = go.dataset.goto; }],
    ["[data-tab]", t => { location.hash = t.dataset.tab; }],
    ["[data-request]", request],
    ["[data-toggle]", toggle],
    ["[data-remove]", remove],
    ["[data-verdict]", v => ux.verdict(v)],
  ];
  document.addEventListener("click", e => {
    for (const [selector, act] of CLICKS) {
      const el = e.target.closest(selector);
      if (el) return act(el);
    }
  });
})();
