// stylelint for this repository's own CSS (lint.sh, F-96): the shared look, the Tests dashboard and its session pages,
// the UX suite's page and the website. The recommended rules: likely mistakes (unknown properties and units, invalid
// colours, deprecated values, duplicates); the layout stays as written, as ESLint leaves the JavaScript's.
// E11-F1-04: crissp's hard limits for CSS (crissp/testsuite/lib/limits.py; test_lint_limits.py holds these equal to it)
const LIMITS = { css_nesting: 3, css_compound: 4, css_specificity: 4 };

export default {
  extends: ["stylelint-config-recommended"],
  rules: {
    // the sheets are ordered by component, not by specificity: a later, weaker selector styles another element
    "no-descending-specificity": null,
    // nested, specific CSS is as hard to change as a deep function: at most 3 rules deep, 4 compound selectors and
    // 0,4,0 specificity in one selector, and never an id
    "max-nesting-depth": LIMITS.css_nesting,
    "selector-max-compound-selectors": LIMITS.css_compound,
    "selector-max-id": 0,
    "selector-max-specificity": `0,${LIMITS.css_specificity},0`,
  },
};
