/* The Tests dashboard's Journeys tab: a journey is an E2E test of the real interface and its documentation page at the
   same time. Per level each journey, per language its steps with what was clicked and checked, the shots following
   the theme; a journey that is out of date says where it failed. */
(() => {
  const T = window.Tests, R = T.run;
  if (!R) return;
  const { badge, esc, only } = T.kit;
  const S = R.S, journeys = R.journeys, root = document.documentElement;
  const LEVEL = { beginner: "Beginner", professional: "Professional", advanced: "Advanced", architect: "Architect" };
  const STATUS = { verified: ["passed", "verified"], "out-of-date": ["failed", "out of date"], "never-verified": ["missing", "never verified"] };
  const ACTION = { type: "Type", choose: "Choose" };
  const theme = () => (root.dataset.theme === "light" ? "light" : "dark");

  function shot(j, st, im) {
    const view = Object.keys(im.crop).length ? "crop" : "full";
    return `<img class="jshot" loading="lazy" data-light="${j.base + im[view].light}" data-dark="${j.base + im[view].dark}" data-shot="${esc(st.title)}"
        data-full-light="${j.base + im.full.light}" data-full-dark="${j.base + im.full.dark}" src="${j.base + im[view][theme()]}" alt="${esc(st.title)}">`;
  }

  function step(j, st) {
    const acts = st.actions.map(a => `<li value="${a.n}">${ACTION[a.kind] || "Click"} <b>${esc(a.label)}</b>${a.value ? `: <code>${esc(a.value)}</code>` : ""}</li>`).join("");
    return `<div class="jstep"><h4>${st.n}. ${esc(st.title)}</h4><p>${esc(st.text)}</p>${acts ? `<ol>${acts}</ol>` : ""}
      <div class="jshots">${st.images.map(im => shot(j, st, im)).join("")}</div>${st.see.map(x => `<p class="jsee">✓ ${esc(x)}</p>`).join("")}</div>`;
  }

  const failure = x => `<div class="card" style="border-color:var(--red)"><b>${x.lang.toUpperCase()}: ${esc(STATUS[x.status][1])}</b>
        ${x.failed_at ? `<span class="muted small"> · failed ${esc(x.failed_at)}</span>` : ""}<pre class="log">${esc(x.error)}</pre>
        ${x.failure ? `<img class="jshot" src="${x.failure}" data-shot="failure" alt="The screen when it failed">` : ""}</div>`;

  /* one journey in all its languages: the first is shown, the others a button away */
  function card(langs) {
    const j = langs[0];
    const status = langs.map(x => `<span class="badge ver">${x.lang.toUpperCase()}</span> ${badge(...STATUS[x.status])}`).join(" &nbsp; ");
    return `<details class="card journey"><summary><b>${esc(j.title)}</b> <span class="muted small">${langs.map(x => (x.lang !== j.lang ? esc(x.title) : "")).join("")}</span>
        <span class="jmeta">${status} <span class="muted small">· ${j.steps.length} steps · verified ${esc(j.verified_at)} · ${esc(j.commit)}</span></span></summary>
      ${langs.filter(x => x.status !== "verified").map(failure).join("")}<p class="muted">${esc(j.intro)}</p>
      ${only(j.capabilities.length, () => `<p class="small">Documents: ${j.capabilities.map(c => `<code>${esc(c)}</code>`).join(" ")}</p>`)}
      <div class="jlang">${langs.map(x => `<button data-jlang="${x.lang}" class="${x === j ? "on" : ""}">${x.lang.toUpperCase()}</button>`).join("")}</div>
      ${langs.map(x => `<div class="jsteps" data-lang="${x.lang}" ${x === j ? "" : "hidden"}>${x.steps.map(st => step(x, st)).join("")}</div>`).join("")}</details>`;
  }

  function draw() {
    if (!journeys.length) return `<div class="card">No journeys recorded yet. They run with <code>crissp/check-all.sh</code> (not in quick mode).</div>`;
    const byId = new Map();
    for (const j of journeys) byId.set(j.id, [...(byId.get(j.id) || []), j]);
    const all = [...byId.values()];
    const n = st => all.filter(langs => langs.every(j => j.status === st)).length, late = all.length - n("verified");
    const steps = all.reduce((sum, langs) => sum + langs[0].steps.length, 0);
    const shots = journeys.reduce((sum, j) => sum + j.steps.reduce((k, st) => k + st.images.length, 0), 0);
    const levels = Object.keys(LEVEL).map(l => [l, all.filter(langs => langs[0].level === l)]).filter(([, list]) => list.length);
    return `<div class="grid kpis" style="margin-bottom:14px">
        <div class="card kpi"><div class="l">Journeys</div><div class="v">${all.length}</div><div class="s">${steps} steps · ${[...new Set(journeys.map(j => j.lang.toUpperCase()))].join(" + ")}</div></div>
        <div class="card kpi"><div class="l">Verified</div><div class="v" style="color:var(--green)">${n("verified")}</div><div class="s">ran green in every language, screenshots current</div></div>
        <div class="card kpi"><div class="l">Out of date</div><div class="v" style="color:${late ? "var(--red)" : "var(--muted)"}">${late}</div><div class="s">a screen changed: the page says so</div></div>
        <div class="card kpi"><div class="l">Screenshots</div><div class="v">${shots * 4}</div><div class="s">close-up + full screen, light + dark</div></div></div>
      <p class="muted small">${esc(S.texts?.journeys ?? "A journey is an E2E test of the real interface and its documentation page at the same time:")}
        the pink frame and number mark exactly what the test clicked; the green ✓ marks what it checked.</p>
      ${levels.map(([l, list]) => `<h3 class="level-h">${LEVEL[l]}</h3>` + list.map(card).join("")).join("")}`;
  }

  T.tabs.journeys = { draw };
})();
