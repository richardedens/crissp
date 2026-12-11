/* The Complexity page (E11-F5-01): the filters per part and language, the candidates (every function over a limit, the
   worst first) with their scores, tests and the PBI that takes them or the command that plans their rewrite, and the
   clean paths. */
(() => {
  const Cx = window.Cx, { esc, badge } = window.Look;

  const option = (value, label, chosen) => `<option value="${esc(value)}"${value === chosen ? " selected" : ""}>${esc(label)}</option>`;
  const select = (key, label, values, chosen) => `<label class="filter"><span class="label">${label}</span>
      <select data-filter="${key}" aria-label="${label}">${option("", `Every ${label.toLowerCase()}`, chosen)}${values.map(v => option(v, v, chosen)).join("")}</select></label>`;

  const toolbar = (s, f) => `<div class="toolbar">${select("part", "Part", Cx.data.parts(s), f.part)}${select("language", "Language", Cx.data.languages(s), f.language)}</div>`;

  /* a score's cell; data-l names it where a phone shows the row as a card, without the table's head */
  function score(c, [key, label], held) {
    if (c[key] === null || c[key] === undefined) return `<td class="num muted" data-l="${label}" title="measured in Python only">—</td>`;
    if (!Cx.data.over(c, key)) return `<td class="num" data-l="${label}">${c[key]}</td>`;
    return `<td class="num" data-l="${label}"><b class="over" title="over the limit of ${held[key]}">▲ ${c[key]}</b></td>`;
  }

  function tests(c) {
    const reached = c.reached ? `<div class="small muted">reached by ${Cx.data.plural(c.reached, "test")}</div>` : "";
    if (!c.tests.length) return `<td data-l="Tests">${badge("missing", "no test of its own")}${reached}</td>`;
    return `<td data-l="Tests" title="${esc(c.tests.join("\n"))}">${Cx.data.plural(c.tests.length, "test")}${reached}</td>`;
  }

  function action(c, i, f) {
    if (c.pbi) return `<td class="wide"><a class="pbi" href="/dashboard/#board?q=${encodeURIComponent(c.pbi)}">${esc(c.pbi)}</a></td>`;
    const shown = f.plan === i ? `<div class="plan"><code>${esc(c.plan)}</code> <button class="ghost" data-copy="${esc(c.plan)}">Copy</button></div>` : "";
    return `<td class="wide"><button class="ghost" data-plan="${i}" aria-expanded="${f.plan === i}">Plan a rewrite</button>${shown}</td>`;
  }

  const row = (c, i, s, f) => `<tr><td class="fn"><b>${esc(c.function)}</b><div class="path small muted" title="${esc(Cx.data.where(c))}">${esc(Cx.data.where(c))}</div></td>
      <td class="small" data-l="Part">${esc(c.part)} · ${esc(c.language)}</td>${Cx.data.LIMITS.map(limit => score(c, limit, s.held)).join("")}${tests(c)}${action(c, i, f)}</tr>`;

  function candidates(s, f) {
    const shown = Cx.data.filtered(s.candidates.map((c, i) => ({ ...c, i })), f);
    const head = Cx.data.LIMITS.map(([key, label]) => `<th class="num" title="at most ${s.held[key]}">${label}</th>`).join("");
    const body = shown.length ? shown.map(c => row(c, c.i, s, f)).join("") : `<tr><td colspan="9" class="muted">Nothing over the limits here.</td></tr>`;
    return `<section class="card" aria-label="Candidates"><h3>${Cx.data.plural(shown.length, "candidate")} to rewrite</h3>
      <p class="muted small">Every function over one of the limits, the worst first; ▲ marks the score over its limit. A candidate a PBI already takes links to it; another offers the command that plans its rewrite.</p>
      <div class="scroll"><table class="cands"><thead><tr><th>Function</th><th>Part</th>${head}<th>Tests</th><th>Rewrite</th></tr></thead>
      <tbody>${body}</tbody></table></div></section>`;
  }

  const clean = paths => `<section class="card" aria-label="Clean paths"><h3>Clean paths</h3>
      <p class="muted small">Folders with nothing over the limits; they stay clean (crissp/testsuite/clean-paths.json).</p>
      ${paths.length ? `<ul class="chips">${paths.map(p => `<li class="chip">${esc(p)}</li>`).join("")}</ul>` : `<p class="muted">No clean path yet.</p>`}</section>`;

  Cx.table = { toolbar, candidates, clean };
})();
