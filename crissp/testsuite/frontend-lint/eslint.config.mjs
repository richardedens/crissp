// crissp: the frontend lint (ESLint 9, flat config), run by lib/frontend_lint.py with crissp's own tools.
import process from "node:process";
import js from "@eslint/js";
import { defineConfig } from "eslint/config";
import jsxA11y from "eslint-plugin-jsx-a11y";
import react from "eslint-plugin-react";
import reactHooks from "eslint-plugin-react-hooks";
import sonarjs from "eslint-plugin-sonarjs";
import globals from "globals";
import tseslint from "typescript-eslint";

// No ignores: lib/frontend_lint.py names the files, the project's own (git lists them), never a build folder (F-150).
// React's hooks: their two rules of correctness (F-151). The React Compiler's rules (set-state-in-effect, refs,
// immutability, purity, …: the plugin's whole recommended set) only for a project that uses the compiler and says so
// (frontend_lint --react-compiler, which sets CRISSP_REACT_COMPILER).
const hooks =
  process.env.CRISSP_REACT_COMPILER === "1"
    ? reactHooks.configs.flat.recommended
    : {
        plugins: { "react-hooks": reactHooks },
        rules: { "react-hooks/rules-of-hooks": "error", "react-hooks/exhaustive-deps": "error" },
      };

// E11-F1-03: crissp's hard limits for readable code (crissp/testsuite/lib/limits.py; test_lint_limits.py holds these
// equal to it, and crissp's lint/planted.py proves each one with code planted one over it)
const LIMITS = { ccn: 10, cognitive: 10, nesting: 3, nloc: 50, file_lines: 400, statements: 50, params: 4, nested_callbacks: 3, component_lines: 150, jsx_depth: 5 };
const TESTS = ["**/*.test.{js,jsx,ts,tsx}"];
const functionLines = (max) => ["error", { max, skipBlankLines: true, skipComments: true, IIFEs: true }];

const readable = {
  complexity: ["error", LIMITS.ccn],
  "sonarjs/cognitive-complexity": ["error", LIMITS.cognitive],
  "max-depth": ["error", LIMITS.nesting],
  "max-lines-per-function": functionLines(LIMITS.nloc),
  "max-lines": ["error", { max: LIMITS.file_lines, skipBlankLines: true, skipComments: true }],
  "max-statements": ["error", LIMITS.statements],
  "max-params": "off", // TypeScript's own instead: it knows a `this` parameter is none
  "@typescript-eslint/max-params": ["error", { max: LIMITS.params }],
  "max-nested-callbacks": ["error", LIMITS.nested_callbacks],
  "no-nested-ternary": "error",
  "no-else-return": ["error", { allowElseIf: false }],
  "react/jsx-max-depth": ["error", { max: LIMITS.jsx_depth }],
  "react/no-multi-comp": ["error", { ignoreStateless: true }],
};

export default defineConfig([
  js.configs.recommended,
  tseslint.configs.recommended,
  hooks,
  jsxA11y.flatConfigs.recommended,
  {
    files: ["**/*.{js,jsx,mjs,ts,tsx}"],
    languageOptions: { globals: globals.browser, parserOptions: { ecmaFeatures: { jsx: true } } },
    plugins: { react, sonarjs },
    settings: { react: { version: "detect" } },
    rules: { "react/no-danger": "error", ...readable },
  },
  // a React component may be longer than a function: one job, at most 150 lines
  { files: ["**/*.tsx"], rules: { "max-lines-per-function": functionLines(LIMITS.component_lines) } },
  // a test may be long (one flat scenario), never branchy: complexity and nesting hold as everywhere
  { files: TESTS, rules: { "max-lines-per-function": "off", "max-statements": "off" } },
]);
