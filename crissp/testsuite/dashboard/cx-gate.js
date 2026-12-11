/* The Complexity page (E11-F5-01): the quality gate's verdict (new code within the limits, legacy not grown, everything
   measured) and the ratings per part, A to E by the share of the code that sits in functions over the limits. */
(() => {
  const Cx = window.Cx, { esc } = window.Look;
  const GRADE = { A: "at most 5%", B: "at most 10%", C: "at most 20%", D: "at most 50%", E: "more than 50%" };

  const check = (ok, label, items) => `<li class="cond ${ok ? "pass" : "fail"}"><span class="mark" aria-hidden="true">${ok ? "✓" : "✗"}</span>
      <span><b>${label}</b> <span class="muted small">${ok ? "passed" : "failed"}</span>
      ${items.length ? `<ul class="small">${items.map(r => `<li>${esc(r)}</li>`).join("")}</ul>` : ""}</span></li>`;

  function verdict(v) {
    const conditions = [check(!v.new.length, "New code within the limits", v.new), check(!v.grown.length, "Legacy not grown", v.grown)];
    if (v.problems.length) conditions.push(check(false, "Everything measured", v.problems));
    return `<section class="card gate ${v.ok ? "pass" : "fail"}" aria-label="Quality gate">
      <div class="gate-head"><span class="label">Quality gate</span><b class="gate-word">${v.ok ? "Passed" : "Failed"}</b></div>
      <ul class="conds">${conditions.join("")}</ul></section>`;
  }

  const grade = p => `<span class="grade g-${p.rating}" title="${esc(p.share)}% of the code is over the limits: ${GRADE[p.rating]}">${p.rating}</span>`;

  const side = p => `<div class="card kpi rated">${grade(p)}<div><div class="l">${esc(p.name)}</div>
      <div class="s">${p.share}% over the limits · ${Cx.data.plural(p.over, "line")} of ${p.lines} · ${Cx.data.plural(p.files, "file")}</div></div></div>`;

  const folder = p => `<tr><td>${grade(p)}</td><td class="path"><button class="link" data-part="${esc(p.name)}" title="Show only ${esc(p.name)}">${esc(p.name)}</button></td>
      <td class="num">${p.share}%</td><td class="num">${p.over} of ${p.lines}</td></tr>`;

  function ratings(parts) {
    const sides = parts.filter(p => p.kind === "part"), folders = parts.filter(p => p.kind === "folder");
    return `<section aria-label="Ratings"><div class="grid kpis">${sides.map(side).join("")}</div>
      ${folders.length ? `<details class="card folders"><summary>Ratings of ${Cx.data.plural(folders.length, "folder")}, the worst ${esc(worstOf(folders))}</summary>
        <div class="scroll"><table><thead><tr><th>Rating</th><th>Folder</th><th class="num">Over</th><th class="num">Lines over</th></tr></thead>
        <tbody>${folders.map(folder).join("")}</tbody></table></div></details>` : ""}</section>`;
  }

  const worstOf = folders => folders.reduce((a, b) => (b.share > a.share ? b : a)).name;

  Cx.gate = { verdict, ratings };
})();
