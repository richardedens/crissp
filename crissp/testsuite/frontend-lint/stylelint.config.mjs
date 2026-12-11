// crissp: the frontend style lint, run by lib/frontend_lint.py with crissp's own tools. The same rules as crissp's own
// CSS (testsuite/lint/stylelint.config.mjs, F-96): the recommended ones, likely mistakes (unknown properties and units,
// invalid colours, deprecated values, duplicates); the layout stays as written (F-151).
// No ignoreFiles: stylelint reads them from this file's folder (crissp's cache), so they never matched a project's
// build output. lib/frontend_lint.py names the files instead: the project's own, never a build folder (F-150).
// E11-F1-04: crissp's hard limits for CSS (crissp/testsuite/lib/limits.py; test_lint_limits.py holds these equal to it)
const LIMITS = { css_nesting: 3, css_compound: 4, css_specificity: 4 };

export default {
  extends: ["stylelint-config-recommended"],
  rules: {
    // sheets are often ordered by component, not by specificity: a later, weaker selector styles another element,
    // and reordering them safely needs a look at every screen
    "no-descending-specificity": null,
    // nested, specific CSS is as hard to change as a deep function: at most 3 rules deep, 4 compound selectors and
    // 0,4,0 specificity in one selector, and never an id
    "max-nesting-depth": LIMITS.css_nesting,
    "selector-max-compound-selectors": LIMITS.css_compound,
    "selector-max-id": 0,
    "selector-max-specificity": `0,${LIMITS.css_specificity},0`,
  },
};
