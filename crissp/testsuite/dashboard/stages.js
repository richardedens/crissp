/* The Stages page (F-130): where the work is in the six stages of the agentic SDLC (Discover, Plan, Build, Verify,
   Review, Release), read from the backlog, the release certificate, git and the UX suite (lib/stages.py, the same as
   the crissp tool `stage`), drawn by stages-view.js. Ask Claude and Ask Vibe copy the command; Discover can start the
   UX team's rounds here, as the UX page does (POST /ux/api/request). It asks stages.json every five seconds while it
   is open. Nothing here starts a check, tags, pushes or publishes. */
(() => {
  const St = window.Stages, $ = sel => document.querySelector(sel);
  const { esc } = St;

  function render(d) {
    if (window.Look) Look.brand(d.product, d.monogram, "Stages");
    const now = d.stages.find(s => s.key === d.current) || d.stages[0];
    $("#stamp").textContent = `The work is in ${now.name} · live`;
    $("#view").innerHTML = St.page(d, now);
  }

  async function copy(button) {
    const said = button.parentElement.querySelector(".copied");
    try {
      await navigator.clipboard.writeText(button.dataset.copy);
      said.textContent = `Copied: ${button.dataset.copy}`;
    } catch {
      said.textContent = `Copy this: ${button.dataset.copy}`;
    }
  }

  /* what the UX suite answered a start: queued behind another round, started, or why not */
  function answered(ok, answer) {
    if (!ok) return answer.error;
    return answer.queued ? `queued, place ${answer.queued}: ${answer.why}` : "started: the UX page follows it";
  }

  async function start(button) {
    const said = button.parentElement;
    button.disabled = true;
    try {
      const r = await fetch("/ux/api/request", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ kind: button.dataset.kind, walk: button.dataset.walk }) });
      const answer = await r.json();
      said.insertAdjacentHTML("beforeend", `<span class="small ${r.ok ? "copied" : "muted"}">${esc(answered(r.ok, answer))}</span>`);
    } catch {
      said.insertAdjacentHTML("beforeend", `<span class="small muted">The UX suite did not answer.</span>`);
    }
  }

  document.addEventListener("click", e => {
    const b = e.target.closest("button[data-copy], button[data-kind]");
    if (!b) return;
    if (b.dataset.copy) copy(b); else start(b);
  });

  let last = "";
  async function poll() {
    if (document.hidden) return;
    try {
      const r = await fetch("stages.json", { cache: "no-store" });
      if (!r.ok) throw new Error(String(r.status));
      const text = await r.text();
      if (text !== last) { last = text; render(JSON.parse(text)); }
    } catch {
      if (!last) $("#view").innerHTML = `<div class="card">This page needs the crissp server: <code>crissp dashboard</code>, then open <code>/stages</code>.</div>`;
    }
  }
  poll();
  setInterval(poll, 5000);
  document.addEventListener("visibilitychange", poll);
})();
