/* The workers page (E1-F1-04): this machine's CPUs and memory, and per step that runs (or ran) how its tests are spread
   over the workers (workers-step.js). It asks workers.json (lib/serve.py → lib/workers.py state()) every two seconds
   while it is open; nothing else, nothing from outside. Served without the server (a plain file), it says so. */
(() => {
  const W = window.Workers, $ = sel => document.querySelector(sel);
  const { esc, plural } = W;
  const gb = mb => (mb == null ? "unknown" : `${(mb / 1024).toFixed(1)} GB`);

  function machine(s) {
    const m = s.machine, w = s.would;
    return `<section class="grid kpis">
      <div class="card kpi"><div class="l">CPUs</div><div class="v">${m.cpus}</div><div class="s">${esc(m.cpu_from)}</div></div>
      <div class="card kpi"><div class="l">Memory</div><div class="v">${gb(m.memory_mb)}</div><div class="s">${gb(m.available_mb)} available · ${esc(m.memory_from)}</div></div>
      <div class="card kpi"><div class="l">A parallel step gets</div><div class="v">${plural(w.workers, "worker")}</div><div class="s">${esc(w.why)}</div></div>
    </section>`;
  }

  function render(s) {
    if (window.Look) Look.brand(s.product, s.monogram, "Workers");
    $("#stamp").textContent = `${new Date(s.now * 1000).toLocaleTimeString()} · live`;
    const steps = s.steps.length ? s.steps.map(W.step).join("")
      : `<div class="card">No run yet. Start <code>crissp check</code> or <code>crissp check-all</code>: a parallel step's workers fill in here while it runs.</div>`;
    $("#view").innerHTML = machine(s) + steps;
  }

  let last = "";
  async function poll() {
    if (document.hidden) return;
    try {
      const r = await fetch("workers.json", { cache: "no-store" });
      if (!r.ok) throw new Error(String(r.status));
      const text = await r.text();
      if (text !== last) { last = text; render(JSON.parse(text)); }
    } catch {
      if (!last) $("#view").innerHTML = `<div class="card">This page needs the crissp server: <code>crissp dashboard</code>, then open <code>/workers</code>.</div>`;
    }
  }
  poll();
  setInterval(poll, 2000);
  document.addEventListener("visibilitychange", poll);
})();
