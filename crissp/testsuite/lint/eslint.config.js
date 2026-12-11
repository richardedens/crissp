// ESLint for this repository's plain JavaScript (lint.sh): the shared look, the Tests dashboard and the UX suite's page.
// Browser scripts (no modules, no build), each wrapped in its own function; what they share goes through window:
// window.Look (crissp/look/look.js).
import js from "@eslint/js";
import globals from "globals";
import sonarjs from "eslint-plugin-sonarjs";

// E11-F1-03: crissp's hard limits for readable code (crissp/testsuite/lib/limits.py; test_lint_limits.py holds these
// equal to it, and planted.py proves each one with code planted one over it). What crissp's own code had when they came
// is held by the lint ratchet (own_lint.py): it only goes down, and a new or changed file is clean.
const LIMITS = { ccn: 15, cognitive: 15, nesting: 4, nloc: 60, file_lines: 500, statements: 50, params: 6, nested_callbacks: 3 };
const TESTS = ["**/*.test.js"];

export default [
  js.configs.recommended,
  {
    files: ["**/*.js"],
    languageOptions: {
      ecmaVersion: 2022,
      sourceType: "script",
      globals: { ...globals.browser, Look: "readonly" },
    },
    linterOptions: { reportUnusedDisableDirectives: "error" },
  },
  {
    plugins: { sonarjs },
    rules: {
      complexity: ["error", LIMITS.ccn],
      "sonarjs/cognitive-complexity": ["error", LIMITS.cognitive],
      "max-depth": ["error", LIMITS.nesting],
      "max-lines-per-function": ["error", { max: LIMITS.nloc, skipBlankLines: true, skipComments: true, IIFEs: true }],
      "max-lines": ["error", { max: LIMITS.file_lines, skipBlankLines: true, skipComments: true }],
      "max-statements": ["error", LIMITS.statements],
      "max-params": ["error", LIMITS.params],
      "max-nested-callbacks": ["error", LIMITS.nested_callbacks],
      "no-nested-ternary": "error",
      "no-else-return": ["error", { allowElseIf: false }],
    },
  },
  // a test may be long (one flat scenario), never branchy: complexity and nesting hold as everywhere
  { files: TESTS, rules: { "max-lines-per-function": "off", "max-statements": "off" } },
];
