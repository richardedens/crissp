/* The UX suite's page, its ground (index.html loads it first): the page's state, the API (crissp/uxsuite/api.py), the
   questions the page asks, what it says in the top bar, and the small helpers every tab shares. The page's scripts
   share what they own through window.UX; the look (esc, badge, the theme, the top bar) is the framework's own
   (crissp/look, window.Look). No dependencies, nothing loaded from outside. */
(() => {
  const $ = (sel, el = document) => el.querySelector(sel);
  const { esc, badge } = window.Look;
  window.UX = { S: null, tab: "overview", query: new URLSearchParams(), tabs: {}, $ };
  const ux = window.UX;

  ux.api = async (path, body) => {
    const r = await fetch(path, body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : { cache: "no-store" });
    const data = await r.json();
    if (!r.ok) throw new Error(data.error || r.statusText);
    return data;
  };
  /* the product owner's words in the #why dialog: the text, or null when they cancel */
  ux.ask = (title, hint) => new Promise(done => {
    const d = $("#why");
    $("#why-title").textContent = title; $("#why-hint").textContent = hint || ""; $("#why-text").value = "";
    d.onclose = () => done(d.returnValue === "ok" ? $("#why-text").value.trim() : null);
    d.showModal();
  });

  /* what an action just said stays in the top bar a while, over the poll's redraws */
  const say = text => { $("#stamp").textContent = text; };
  let notice = "", noticeAt = 0;
  ux.tell = text => { notice = text; noticeAt = Date.now(); say(text); };
  ux.sayTeam = () => say(notice && Date.now() - noticeAt < 10000 ? notice : ux.S.team.text);

  ux.last = list => list[list.length - 1];
  ux.avg = scores => {
    const v = Object.values(scores || {}).filter(x => typeof x === "number");
    return v.length ? (v.reduce((a, b) => a + b, 0) / v.length).toFixed(1) : "–";
  };
  const PHASES = { done: ["passed", "done"], failed: ["failed", "failed"] };
  ux.phase = st => {
    const [tone, text] = PHASES[st?.phase] || ["missing", st?.phase || "…"];
    return badge(tone, text);
  };
  ux.minute = at => (at || "").replace("T", " ").slice(0, 16);
  ux.walkOf = id => ux.S.walks.find(w => w.id === id) || ux.S.walks[0];
  ux.name = key => ux.S.personas.find(p => p.key === key)?.name || key;
  ux.persona = key => ux.S.personas.find(p => p.key === key) || { key, name: key, role: "", device: "" };
  ux.who = key => {
    const p = ux.persona(key);
    return `<span class="who"><span class="avatar" aria-hidden="true">${esc((p.name || "?")[0])}</span><b>${esc(p.name)}</b></span>`;
  };
})();
