/* The workers page (workers.html), one step: how far it is and how long it has left, what passed, failed and was
   skipped, and per worker how busy it was and what it runs now (or ran last). Pure: shared through window.Workers
   with workers.js. */
(() => {
  const W = (window.Workers = window.Workers || {});
  const ESCAPED = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
  const esc = v => String(v ?? "").replace(/[&<>"']/g, c => ESCAPED[c]);
  const badge = (status, text) => `<span class="badge ${esc(status)}">${esc(text ?? status)}</span>`;
  const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;
  const TONE = { running: "area", passed: "passed", failed: "failed", stopped: "missing" };

  function secs(s) {
    if (s == null) return "";
    return s >= 90 ? `${Math.floor(s / 60)} min ${s % 60} s` : `${s} s`;
  }

  /* a test id as file and name: tests/test_a.py::Case::test_two → tests/test_a.py, Case::test_two */
  function named(id) {
    const [file, ...rest] = String(id || "").split("::");
    return { file, name: rest.join("::") };
  }

  function doing(l) {
    if (l.now) {
      const cur = named(l.now);
      return `<b>${esc(cur.name)}</b> <span class="muted">${esc(cur.file)} · ${secs(l.since)}</span>${l.quiet ? " " + badge("missing", "quiet") : ""}`;
    }
    if (!l.last) return `<span class="muted">nothing yet</span>`;
    const last = named(l.last);
    return `<span class="muted">last: ${esc(last.name)} · ${esc(last.file)}</span>`;
  }

  function lane(l, st) {
    const share = st.elapsed ? Math.min(100, Math.round((l.busy / st.elapsed) * 100)) : 0;
    return `<tr><td><code>${esc(l.worker)}</code></td>
      <td><div class="lane-busy"><div class="bar" style="--c:var(--accent)"><i style="width:${share}%"></i></div><span class="muted">${share}%</span></div></td>
      <td>${l.done} ${l.failed ? badge("failed", l.failed) : ""} ${l.skipped ? badge("skipped", l.skipped) : ""}</td>
      <td class="lane-now">${doing(l)}</td></tr>`;
  }

  function progress(st) {
    if (st.collected) return Math.round((st.done / st.collected) * 100);
    return st.status === "running" ? 0 : 100;
  }

  function left(st) {
    if (st.left == null) return "";
    return st.left < 1 ? " · almost done" : ` · about ${secs(st.left)} left`;
  }

  const lanes = st => (st.lanes.length ? `<table class="lanes"><thead><tr><th>Worker</th><th>Busy</th><th>Done</th><th>${st.status === "running" ? "Now" : "Last"}</th></tr></thead>
        <tbody>${st.lanes.map(l => lane(l, st)).join("")}</tbody></table>` : `<p class="muted">No test has finished yet.</p>`);
  const failed = st => (st.failed.length ? `<details><summary>${plural(st.failed.length, "failed test")}</summary><ul class="lines">${st.failed.map(f => `<li>${esc(f)}</li>`).join("")}</ul></details>` : "");

  function step(st) {
    const o = st.outcomes;
    return `<article class="card step">
      <header class="step-head"><h2>${esc(st.label)}</h2>${badge(TONE[st.status] || "ver", st.status)}
        <span class="muted">${plural(st.workers, "worker")}${st.why ? ` · ${esc(st.why)}` : ""}</span></header>
      <div class="step-progress"><div class="bar" style="--c:${o.failed ? "var(--red)" : "var(--green)"}"><i style="width:${progress(st)}%"></i></div>
        <span>${st.done}${st.collected ? ` of ${st.collected}` : ""} tests · ${secs(st.elapsed)}${left(st)}</span>
        ${badge("passed", `${o.passed} passed`)} ${o.failed ? badge("failed", `${o.failed} failed`) : ""} ${o.skipped ? badge("skipped", `${o.skipped} skipped`) : ""}</div>
      ${lanes(st)}
      ${failed(st)}
    </article>`;
  }

  Object.assign(W, { esc, plural, step });
})();
