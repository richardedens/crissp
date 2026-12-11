/* The UX suite's page, started (index.html loads it last): reads /ux/api/state (crissp/uxsuite/api.py) and shows the
   walks, the team's rounds and advice, its designs, the product owner's verdicts, the team and the rules; writes
   verdicts, requests, personas and rules back. Every tab is its own script (ux-<tab>.js); what they share is in
   ux-core.js and ux-parts.js. The look, the theme and the top bar are the framework's own (crissp/look). */
(() => {
  const ux = window.UX, { esc } = window.Look, $ = ux.$;
  const TABS = [["overview", "Overview"], ["review", "Review"], ["map", "Map"], ["jobs", "Jobs"], ["rounds", "Rounds & advice"], ["proposals", "Designs"], ["team", "Team"], ["rules", "Rules"]];

  ux.render = () => {
    $("#tabs").innerHTML = TABS.map(([k, l]) => `<button role="tab" data-tab="${k}" aria-selected="${k === ux.tab}">${l}</button>`).join("");
    $("#view").innerHTML = (ux.tabs[ux.tab] || ux.tabs.overview)();
    ux.fit();
    if (ux.query.get("key")) $(`[id="p-${CSS.escape(ux.query.get("key"))}"]`)?.scrollIntoView();
  };

  function route() {
    const h = decodeURIComponent(location.hash.slice(1));
    if (h.startsWith("proposal=")) {  // a deep link from the Tests board: /ux/#proposal=<walk>#v<n>
      const key = h.slice(9);
      ux.tab = "proposals"; ux.query = new URLSearchParams({ walk: key.split("#")[0], key });
      return;
    }
    const [k, q] = location.hash.slice(1).split("?");
    ux.tab = TABS.some(([t]) => t === k) ? k : "overview"; ux.query = new URLSearchParams(q || "");
  }

  let seen = "";
  ux.load = async (force = true) => {
    try {
      const next = await ux.api("api/state"), text = JSON.stringify(next);
      if (!force && text === seen) return;  // the poll redraws only what changed: an open mockup stays open
      ux.S = next; seen = text;
    } catch (e) { $("#view").innerHTML = `<div class="card">The UX suite does not answer: ${esc(e.message)}</div>`; return; }
    if (ux.S.error) { $("#view").innerHTML = `<div class="card"><b>The configuration is wrong:</b> ${esc(ux.S.error)}</div>`; return; }
    window.Look.brand(ux.S.product, ux.S.monogram, "UX");
    ux.sayTeam();
    ux.render();
  };

  /* a persona or rule form saved: its ticks are booleans, a rule's m:<check> ticks the checks the browser runs */
  function bodyOf(f) {
    const kind = f.dataset.form, data = Object.fromEntries(new FormData(f));
    const measure = Object.keys(data).filter(k => k.startsWith("m:")).map(k => { delete data[k]; return k.slice(2); });
    const own = kind === "persona" ? { key: f.dataset.key || undefined, moderator: !!data.moderator } : { id: f.dataset.key || undefined };
    return { ...data, on: !!data.on, ...(kind === "rule" ? { measure } : {}), ...own };
  }
  document.addEventListener("submit", async e => {
    const f = e.target.closest("form[data-form]");
    if (!f) return;
    e.preventDefault();
    const kind = f.dataset.form, body = bodyOf(f);
    try { await ux.api(`api/${kind}`, { [kind]: body }); ux.tell(`Saved ${kind === "persona" ? body.name : body.title}`); location.hash = kind === "persona" ? "team" : "rules"; }
    catch (err) { ux.tell(err.message); }
    return ux.load();
  });
  document.addEventListener("change", e => {
    if (e.target.id === "walk") location.hash = `${e.target.dataset.to}?walk=${encodeURIComponent(e.target.value)}`;
  });
  window.addEventListener("hashchange", () => { route(); if (ux.S && !ux.S.error) ux.render(); });
  route();
  ux.load();
  setInterval(() => { if (!document.hidden && !document.querySelector("dialog[open], form.edit")) ux.load(false); }, 5000);  // never under a form being filled in
})();
