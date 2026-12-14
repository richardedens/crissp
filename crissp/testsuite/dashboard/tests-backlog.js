/* The Tests dashboard's Backlog tab (E3-F4-01): its counts, then its sub-tabs, Board (tests-board.js), Findings and
   Decisions (tests-backlog-notes.js) and Moves (tests-board-notes.js), only the chosen one drawn. The chosen one is in
   the address (#backlog/<sub-tab>, app.js reads it), so a reload or a link opens it; an unknown one opens Board. */
(() => {
  const T = window.Tests, R = T.run;
  if (!R?.B) return;
  const MEANS = { review: "waiting for the product owner", doing: "in progress" };
  const SUBS = [["board", "Board", T.board], ["findings", "Findings", T.notes.findings],
    ["decisions", "Decisions", T.notes.decisions], ["moves", "Moves", T.moves.tab]];
  const pick = sub => SUBS.find(([k]) => k === sub) ?? SUBS[0];
  const count = s => R.allPbis.filter(x => x.status === s).length;

  const counts = () => `<div class="grid kpis five" style="margin-bottom:14px">${T.board.COLUMNS.map(([s, l]) => `<div class="card kpi"><div class="l">${l}</div>
      <div class="v st-${s}">${count(s)}</div><div class="s">${MEANS[s] || "PBIs"}</div></div>`).join("")}</div>`;
  const buttons = chosen => `<nav class="subtabs" role="tablist" aria-label="The backlog">${SUBS.map(([k, l]) =>
    `<button role="tab" data-sub="${k}" aria-selected="${k === chosen}">${l}</button>`).join("")}</nav>`;

  function draw(query, where) {
    const [chosen, , shown] = pick(where?.sub);
    return counts() + buttons(chosen) + shown.draw(query);
  }

  function fill(query, where) {
    const [, , shown] = pick(where?.sub);
    if (shown.fill) shown.fill(query);
  }

  T.backlog = { choose: sub => { location.hash = "#backlog/" + sub; T.open(); } };
  T.tabs.backlog = { draw, fill };
})();
