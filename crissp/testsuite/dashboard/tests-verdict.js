/* The Tests dashboard's overview, the answer and the tiles of steps that run no tests: may this go out (F-70), the
   lint and the scans with what each found (F-73), the rules switched off (F-153) and the code quality (F-142). */
(() => {
  const T = window.Tests, R = T.run;
  if (!R) return;
  const { esc, plural, pct, ring, short, stepLink, tint } = T.kit;
  const count = (parts, status) => parts.filter(x => x.status === status).length;

  function verdict() {
    const ran = R.S.steps.filter(s => s.status === "passed" || s.status === "failed");
    if (!ran.length) return `<section class="verdict none"><div class="vicon">…</div><div><h2>No run yet</h2><p class="muted">Run <code>crissp/check-all.sh</code>; this page shows the result as soon as it is there.</p></div></section>`;
    const red = R.S.steps.filter(s => s.status === "failed");
    if (!red.length) return `<section class="verdict ok"><div class="vicon">✓</div><div><h2>Green: ready to release</h2>
      <p class="muted">All ${plural(ran.length, "step")} of the last run passed.</p></div></section>`;
    return `<section class="verdict bad"><div class="vicon">✗</div><div><h2>Not ready to release</h2>
      <p class="muted">${red.length} of ${plural(ran.length, "step")} failed. Fix these first:</p>
      <div class="redlist">${red.map(s => stepLink(s.key, `${esc(short(s.label))}<span>log ›</span>`)).join("")}</div></div></section>`;
  }

  /* what one part (a lint or a scan) says: clean, or how much it found */
  function outcome(x, kind) {
    if (x.status === "passed") return kind.okWord;
    if (x.status !== "failed") return esc(x.status);
    return x[kind.field] === null ? "failed" : plural(x[kind.field], kind.noun);
  }

  function partsHead(parts, kind) {
    const failing = count(parts, "failed"), found = parts.reduce((n, x) => n + (x[kind.field] || 0), 0);
    if (!failing) return count(parts, "passed") === parts.length ? kind.okWord[0].toUpperCase() + kind.okWord.slice(1) : "Not run";
    if (found) return `${found}<span class="unit">${found === 1 ? kind.noun : kind.noun + "s"}</span>`;
    return `${failing}<span class="unit">failing</span>`;
  }

  function partsRing(parts) {
    const ok = count(parts, "passed"), label = `${ok}/${parts.length}`;
    if (count(parts, "failed")) return ring(100, label, "var(--red)");
    return ring(pct(ok, parts.length), label, ok === parts.length ? "var(--green)" : "var(--amber)");
  }

  /* kind: { title, field (what a part counts), noun, okWord, extra (more HTML under the parts) } */
  function partsCard(parts, kind) {
    if (!parts.length) return "";
    return `<div class="card kpi row">${partsRing(parts)}
      <div class="kbody"><div class="l">${kind.title}</div><div class="v">${partsHead(parts, kind)}</div>
      <ul class="parts">${parts.map(x => `<li title="${esc(x.label)}">${stepLink(x.key, `<span>${esc(short(x.label))}</span><b style="color:${tint(x.status)}">${outcome(x, kind)}</b>`)}</li>`).join("")}</ul>${kind.extra || ""}</div></div>`;
  }

  // F-153: the lint rules the project switched off (crissp/testsuite/lint-exceptions.json), each with why: never silent
  function lintOff() {
    const off = R.S.lintExceptions?.off || [], wrong = R.S.lintExceptions?.problems || [];
    if (!off.length && !wrong.length) return "";
    return `<div class="s">${off.length ? `${plural(off.length, "rule")} off:` : ""}</div><ul class="parts off">${off.map(e => `<li title="${esc(`${e.by}, since ${e.since}`)}"><span><code>${esc(e.rule)}</code></span><b class="muted">${esc(e.why)}</b></li>`).join("")}${wrong.map(w => `<li><b style="color:var(--red)">${esc(w)}</b></li>`).join("")}</ul>`;
  }

  // F-142: complexity and duplication, held by a ratchet like coverage (lib/quality.py, results/quality.json)
  function qualityHead(q, bad) {
    if (q.problems?.length) return "Not measured";
    return bad ? plural(q.regressions.length, "regression") : "Holds";
  }

  function quality(q) {
    const d = q.duplication || {}, bad = (q.regressions || []).length + (q.problems || []).length;
    return `<div class="card kpi row click" data-go="steps" data-q="step=quality">${ring(100, bad ? "✗" : "✓", bad ? "var(--red)" : "var(--green)")}
      <div class="kbody"><div class="l">Code quality</div><div class="v">${qualityHead(q, bad)}</div>
      <div class="s">${plural(q.functions_over ?? 0, "complex function")} (above ${esc(q.threshold)}) · ${esc(d.percent ?? 0)}% duplicated · may only get better</div></div></div>`;
  }

  T.verdict = {
    verdict,
    quality: () => (R.S.quality ? quality(R.S.quality) : ""),
    lint: () => partsCard(R.S.lint || [], { title: "Lint", field: "problems", noun: "problem", okWord: "clean", extra: lintOff() }),
    security: () => partsCard(R.S.security || [], { title: "Security", field: "blocking", noun: "finding", okWord: "nothing found" }),
  };
})();
