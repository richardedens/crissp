/* The Tests dashboard's Runs & logs tab (F-70): a step's log per step of the last run, a failed one open and a passed
   one folded; the Overview links straight to a step (?step=<key>), opened and scrolled to. */
(() => {
  const T = window.Tests, R = T.run;
  if (!R) return;
  const { badge, esc, short } = T.kit;

  const log = s => `<details class="card steplog ${esc(s.status)}" id="step-${esc(s.key)}" ${s.status === "failed" ? "open" : ""}>
      <summary>${badge(s.status)}<h3 title="${esc(s.label)}">${esc(short(s.label))}</h3><span class="muted small">${s.seconds}s · results/${esc(s.key)}.log</span></summary>
      <pre class="log wrap">${esc(s.log)}</pre></details>`;

  function open(query) {
    const at = new URLSearchParams(query).get("step"), el = at && document.getElementById("step-" + at);
    if (!el) return;
    el.open = true;
    requestAnimationFrame(() => el.scrollIntoView({ block: "start" }));
  }

  T.tabs.steps = { draw: () => R.S.steps.map(log).join("") || '<p class="muted">No step log.</p>', fill: open };
})();
