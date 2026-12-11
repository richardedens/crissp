/* The Complexity page (E11-F5-01): the distribution of every function's complexity in Sonar's bands, and its trend: one
   column per run of the quality step (results/quality-history.jsonl), the functions above the limit stacked by band. */
(() => {
  const Cx = window.Cx, { esc } = window.Look;
  const TONE = ["a", "b", "c", "d", "e", "e"];
  const ABOVE = 2;  // the bands from 16 up: above the limit
  const W = 600, H = 120, RUNS = 30;

  const bar = (b, i, most) => `<li><span class="band">${esc(b.band)}</span>
      <span class="bar t-${TONE[i]}"><i style="width:${most ? Math.round((b.functions / most) * 100) : 0}%"></i></span>
      <span class="num">${b.functions}</span></li>`;

  function distribution(bands) {
    const most = Math.max(0, ...bands.map(b => b.functions));
    return `<ul class="dist" aria-label="Functions per band of cyclomatic complexity">${bands.map((b, i) => bar(b, i, most)).join("")}</ul>`;
  }

  const above = run => (run.bands || []).slice(ABOVE);
  const total = run => above(run).reduce((a, b) => a + b, 0);

  function column(run, i, step, top) {
    let y = H;
    const parts = above(run).map((n, k) => {
      const h = (n / top) * (H - 10);
      y -= h;
      if (!n) return "";  // an empty band draws nothing
      return `<rect class="t-${TONE[k + ABOVE]}" x="${i * step + 2}" y="${y.toFixed(1)}" width="${Math.max(step - 4, 1).toFixed(1)}" height="${h.toFixed(1)}"></rect>`;
    });
    return `<g><title>${esc(run.at)} ${esc(run.commit || "")}: ${total(run)} above the limit, ${run.candidates} candidates</title>${parts.join("")}</g>`;
  }

  function trend(runs) {
    const shown = runs.slice(-RUNS);
    if (!shown.length) return `<p class="muted">No run in the trend yet: it starts with the next <code>crissp check</code>.</p>`;
    const first = shown[0], last = shown[shown.length - 1];
    const top = Math.max(1, ...shown.map(total)), step = W / shown.length;
    const said = `Candidates ${first.candidates} → ${last.candidates} over ${Cx.data.plural(shown.length, "run")}`;
    return `<p class="small">${esc(said)}</p>
      <svg class="trend" viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(said)}" preserveAspectRatio="none">${shown.map((r, i) => column(r, i, step, top)).join("")}</svg>`;
  }

  const charts = s => `<section class="grid two" aria-label="Distribution and trend">
      <div class="card"><h3>Distribution</h3><p class="muted small">Every function by its cyclomatic complexity; the limit is ${s.held.ccn}.</p>${distribution(s.distribution)}</div>
      <div class="card"><h3>Trend</h3><p class="muted small">Functions above ${s.held.ccn} per run of the quality step, by band.</p>${trend(s.trend)}</div></section>`;

  Cx.charts = { distribution, trend, charts };
})();
