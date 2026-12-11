/* The Activity page (E3-F3-01): what this repository's Claude and Mistral Vibe sessions (F-101) do now, each drawn by
   activity-session.js, and what crissp check's tripwire found. It asks activity.json (lib/serve.py → lib/activity.py
   state()) every two seconds while it is open; the times count on between two answers. */
(() => {
  const A = window.Activity, $ = sel => document.querySelector(sel);
  const { badge, esc, plural, since } = A;

  /* F-180: what crissp check's tripwire found agents doing to get around the rules (F-195: kept in the results, never in the backlog). */
  const OUTCOME = { refused: "refused", asked: "asked, and allowed" };
  const attempt = h => `<li class="agent finished"><div class="agent-head">${badge("missing", h.source)}
        <b>${esc(h.what)}</b>${h.times > 1 ? ` <span class="muted small">${esc(h.times)} times</span>` : ""}
        ${OUTCOME[h.outcome] ? badge("passed", OUTCOME[h.outcome]) : ""}
        <span class="muted small">session ${esc(String(h.session).slice(0, 8))}</span></div>
        <div class="act"><code>${esc(h.command)}</code></div></li>`;

  function tripwire(hits) {
    if (!(hits || []).length) return "";
    return `<article class="card session tripwire"><header class="session-head"><h2>Tripwire</h2>
        ${badge("failed", plural(hits.length, "trick"))}
        <span class="muted small">got past the guard, found by crissp check in the sessions, for you to judge</span></header>
      <ul class="agents">${hits.map(attempt).join("")}</ul></article>`;
  }

  /* F-193: what the guard refused, or the product owner allowed when asked: shown, never a trick to judge. */
  function stopped(tries) {
    if (!(tries || []).length) return "";
    return `<article class="card session tripwire"><header class="session-head"><h2>Stopped</h2>
        <span class="muted small">attempts the guard refused or you were asked about: nothing to judge</span></header>
      <ul class="agents">${tries.map(attempt).join("")}</ul></article>`;
  }

  /* E6-F7-02: the hits the product owner closed (crissp tripwire --seen): counted, never listed again. */
  function closed(n) {
    if (!n) return "";
    return `<div class="card muted small">${plural(n, "trick")} closed by you (crissp tripwire --seen): no longer listed.</div>`;
  }

  function render(d) {
    if (window.Look) Look.brand(d.product, d.monogram, "Activity");
    const busy = d.sessions.filter(s => s.busy).length;
    $("#stamp").textContent = `${busy ? `${plural(busy, "session")} busy` : "nothing running"} · live`;
    $("#view").innerHTML = tripwire(d.tripwire) + closed(d.tripwire_seen) + stopped(d.tripwire_stopped) + (d.sessions.length ? d.sessions.map(A.session).join("")
      : `<div class="card">No Claude or Vibe session wrote in this repository in the last half hour. Earlier sessions are under <a href="/results/sessions/index.html">Sessions</a>.</div>`);
  }

  let last = "";
  async function poll() {
    if (document.hidden) return;
    try {
      const r = await fetch("activity.json", { cache: "no-store" });
      if (!r.ok) throw new Error(String(r.status));
      const text = await r.text();
      if (text !== last) { last = text; render(JSON.parse(text)); }
    } catch {
      if (!last) $("#view").innerHTML = `<div class="card">This page needs the crissp server: <code>crissp dashboard</code>, then open <code>/activity</code>.</div>`;
    }
  }
  const tick = () => document.querySelectorAll("[data-since]").forEach(el => {
    if (el.dataset.since) el.textContent = since(el.dataset.since, el.textContent.startsWith("for "));
  });
  poll();
  setInterval(poll, 2000);
  setInterval(tick, 1000);
  document.addEventListener("visibilitychange", poll);
})();
