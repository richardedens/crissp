/* The Tests dashboard, the run: what window.SUITE (results/data.js, written by crissp/testsuite/lib/collect.py) says,
   counted once for every tab. Without results there is no run, and the tabs draw nothing (app.js says so). */
(() => {
  const T = (window.Tests = window.Tests || {});
  const S = window.SUITE;
  if (!S) return;
  const tests = S.tests, B = S.backlog;
  const pbisOf = e => [...e.features.flatMap(f => f.pbis.map(p => ({ ...p, epic: e, feature: f }))), ...e.items.map(p => ({ ...p, epic: e }))];

  T.run = {
    S,
    B,
    tests,
    pbisOf,
    unit: tests.filter(t => t.suite !== "e2e" && t.suite !== "journeys"),
    e2e: tests.filter(t => t.suite === "e2e"),
    journeys: S.journeys || [],
    failed: tests.filter(t => t.status === "failed").length,
    proven: S.changes.filter(c => c.verdict === "passed").length,
    touched: new Set(S.changes.flatMap(c => c.sources.map(s => s.file))),
    allPbis: B ? B.epics.flatMap(pbisOf) : [],
    threatCount: (S.threats?.boundaries || []).reduce((n, b) => n + b.threats.length, 0),
  };
  T.tabs = {};  // per tab what it draws (draw) and, once drawn, what it fills in and listens to (fill)
})();
