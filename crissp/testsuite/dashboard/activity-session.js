/* The Activity page (activity.html), one session: its head (where it ran, busy or quiet, its agents, how long its
   history is), the advice when the history is long or the context budget is spent (F-104), what it was asked, and
   the orchestrator (the main thread) and every agent it started, each with its latest step and since when. Pure:
   shared through window.Activity with activity.js. Only what Claude sent to its tools is shown, never what came back. */
(() => {
  const A = (window.Activity = window.Activity || {});
  const ESCAPED = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
  const esc = v => String(v ?? "").replace(/[&<>"']/g, c => ESCAPED[c]);
  const badge = (status, text) => `<span class="badge ${esc(status)}">${esc(text ?? status)}</span>`;
  const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;
  const KIND = { read: "reads", change: "changes", run: "runs", ask: "asks you", agent: "starts an agent", other: "uses" };
  const ICON = { read: "R", change: "W", run: "$", ask: "?", agent: "◆", other: "·" };
  const SOURCE = { claude: "Claude Code", vibe: "Mistral Vibe" };
  const FRESH = {
    claude: "<b>/clear</b> between items, <b>/compact</b> in the middle of one",
    vibe: "<b>/clear</b> or a new session in the desktop app between items, <b>/compact</b> in the middle of one",
  };

  /* how long ago (or for how long): seconds, then minutes, then hours */
  function age(iso) {
    if (!iso) return "";
    const s = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 1000));
    if (s < 60) return `${s} s`;
    if (s < 3600) return `${Math.floor(s / 60)} min ${s % 60} s`;
    return `${Math.floor(s / 3600)} h ${Math.floor((s % 3600) / 60)} min`;
  }
  const since = (iso, running) => `${running ? "for " : ""}${age(iso)}${running ? "" : " ago"}`;

  function step(x, running) {
    if (!x || !x.tool) return `<span class="muted">${running ? "starting…" : "no step recorded"}</span>`;
    return `<span class="act-icon k-${esc(x.kind)}" title="${esc(x.tool)}">${esc(ICON[x.kind] || "·")}</span>
      <span class="act-what"><span class="muted">${esc(KIND[x.kind] || "uses")}</span> <b>${esc(x.text || x.tool)}</b></span>
      <span class="act-since muted" data-since="${esc(x.since || "")}">${since(x.since, running)}</span>`;
  }

  const agent = a => `<li class="agent ${a.running ? "running" : "finished"}">
      <div class="agent-head">${a.running ? badge("area", "running") : badge("passed", "finished")}
        <b>${esc(a.name)}</b> <span class="muted small">${esc(a.type)}</span></div>
      <div class="act">${step(a, a.running)}</div></li>`;
  const page = s => `/results/sessions/${encodeURIComponent(s.id)}.html`;
  const agents = s => (s.agents.length ? `${s.agents.filter(a => a.running).length} of ${plural(s.agents.length, "agent")} running` : "no agents");
  const history = s => `<span class="small ${s.long ? "st-review" : "muted"}" title="what the last request carried: every step resends it">history ${Math.round(s.history / 1000)}k tokens</span>`;

  /* Vibe keeps no session page of its own */
  const head = (s, vibe) => `<header class="session-head"><h2>${esc(s.title || "Session " + s.id.slice(0, 8))}</h2>
        <span class="muted small">${esc(SOURCE[s.source] || SOURCE.claude)}</span>
        ${s.busy ? badge("area", "busy") : badge("missing", "quiet")}
        <span class="muted small">${agents(s)}</span>
        ${s.history ? history(s) : ""}
        ${vibe ? "" : `<a class="small" href="${page(s)}">the whole session</a>`}</header>`;

  const advice = (s, vibe) => `${s.long ? `<p class="long-history">${badge("missing", "long history")} Every step now resends more than 300k tokens. ${FRESH[vibe ? "vibe" : "claude"]}; <code>brief</code>, <code>backlog</code> and git bring back what is needed.</p>` : ""}
      ${(s.budget || []).length ? `<p class="long-history">${badge("missing", "context budget")} ${s.budget.map(esc).join(" · ")}</p>` : ""}
      ${s.prompt ? `<p class="session-prompt"><span class="muted">Asked:</span> ${esc(s.prompt)}</p>` : ""}`;

  const work = s => `<div class="orchestrator"><div class="label">Orchestrator · main thread</div><div class="act">${step(s.main, s.busy)}</div></div>
      ${s.agents.length ? `<ul class="agents">${s.agents.map(agent).join("")}</ul>` : ""}
      ${s.earlier ? `<p class="muted small">and ${plural(s.earlier, "earlier agent")}, finished more than an hour ago: <a href="${page(s)}">in the whole session</a></p>` : ""}`;

  A.session = s => `<article class="card session">
      ${head(s, s.source === "vibe")}
      ${advice(s, s.source === "vibe")}
      ${work(s)}
    </article>`;
  Object.assign(A, { esc, badge, plural, since });
})();
