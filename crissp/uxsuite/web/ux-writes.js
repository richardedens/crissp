/* What a click writes: a request for a round, a design or a discovery round, a persona or rule switched on or off,
   and one removed (on the second click). Each goes to the API, says what happened in the top bar and loads the state
   again. */
(() => {
  const ux = window.UX;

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

  ux.writes = { request, toggle, remove };
})();
