// crissp (E11-F10-02): the scores of a file's functions, components and hooks, from the kit's ESLint with crissp's
// config (frontend-lint/eslint.config.mjs). ESLint reports a limit only past it, so its limit rules run at their
// lowest here: every function is reported with its number. The comparison with crissp's limits is lib/refactor_score.py's.
//
//   MEASURED                         a limit rule → [its measure, its number in the message, whose it is]
//   linter(kit)                      the kit's ESLint, crissp's config with the limit rules at their lowest
//   scored(ts, eslint, request)      the answer of score.mjs: each file's units now and at HEAD, and the lint's findings
//
//   request: {"files": [{"file": "<path, from the project's folder>", "head": "<its text at HEAD>" | null}],
//             "function": "<name>" | null (every one)}
//   answer:  {"files": [{file, now: [unit], head: [unit] | null, findings: [{line, column, rule, message}]}]}
//   unit:    {name, kind, line, end, measures: {ccn, cognitive, nloc, nesting, params, jsx_depth, statements}}
//            (cognitive and jsx_depth null for .cjs: crissp's config has no sonarjs and React rules there)
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import os from "node:os";
import path from "node:path";
import process from "node:process";
import { unit, units } from "./ts.mjs";

// "function": the function the message is in (a callback is a function of its own, never its parent's);
// "unit": the named function, component or hook around it, the deepest found
export const MEASURED = {
  complexity: ["ccn", /complexity of (\d+)/, "function"],
  "sonarjs/cognitive-complexity": ["cognitive", /from (\d+) to/, "function"],
  "max-lines-per-function": ["nloc", /too many lines \((\d+)\)/, "function"],
  "max-statements": ["statements", /too many statements \((\d+)\)/, "function"],
  "@typescript-eslint/max-params": ["params", /too many parameters \((\d+)\)/, "function"],
  "max-depth": ["nesting", /too deeply \((\d+)\)/, "unit"],
  "react/jsx-max-depth": ["jsx_depth", /but found (\d+)/, "unit"],
};
const UNPLUGGED = [".cjs"]; // crissp's config gives these no sonarjs and React rules
const LINES = { max: 0, skipBlankLines: true, skipComments: true, IIFEs: true };
const LOWEST = [
  {
    files: ["**/*.{js,jsx,mjs,cjs,ts,tsx}"],
    rules: {
      complexity: ["error", 0],
      "max-depth": ["error", 0],
      "max-lines-per-function": ["error", LINES],
      "max-statements": ["error", 0],
      "@typescript-eslint/max-params": ["error", { max: 0 }],
    },
  },
  {
    files: ["**/*.{js,jsx,mjs,ts,tsx}"],
    rules: { "sonarjs/cognitive-complexity": ["error", 0], "react/jsx-max-depth": ["error", { max: 0 }] },
  },
];

export function linter(kit = process.env.CRISSP_KIT) {
  const { ESLint } = createRequire(path.join(kit, "package.json"))("eslint");
  const config = path.join(kit, "eslint.config.mjs");
  // F-176: an eslint-disable comment does nothing, as in the lint (allowInlineConfig false)
  return new ESLint({ cwd: process.cwd(), overrideConfigFile: config, overrideConfig: LOWEST, allowInlineConfig: false });
}

function zeroes(file) {
  const plugged = !UNPLUGGED.includes(path.extname(file));
  const none = plugged ? 0 : null;
  return { ccn: 0, cognitive: none, nloc: 0, nesting: 0, params: 0, jsx_depth: none, statements: 0 };
}

function functionNodes(ts, sf) {
  const found = [];
  const visit = (node) => {
    if (ts.isFunctionLike(node)) {
      found.push(node);
    }
    ts.forEachChild(node, visit);
  };
  visit(sf);
  return found;
}

// the narrowest of the nodes around a position
function around(nodes, at) {
  const holding = nodes.filter((n) => n.getStart() <= at && at < n.getEnd());
  return holding.reduce((best, n) => (best && best.getWidth() <= n.getWidth() ? best : n), null);
}

function owner(scored, functions, at, whose) {
  const nodes = whose === "function" ? functions : scored.map((s) => s.node);
  const node = around(nodes, at);
  return scored.find((s) => s.node === node);
}

// the units of the file at `at` (its text) with their measures from ESLint's messages; `file` names their kind of file
function measured(ts, { at, file, messages }) {
  const found = units(ts, at).map(({ name, kind, start, end, node }) => ({ name, kind, line: start, end, node, measures: zeroes(file) }));
  if (!found.length) {
    return [];
  }
  const sf = found[0].node.getSourceFile();
  const functions = functionNodes(ts, sf);
  for (const m of messages.filter((msg) => MEASURED[msg.ruleId])) {
    const [measure, pattern, whose] = MEASURED[m.ruleId];
    const hit = owner(found, functions, sf.getPositionOfLineAndCharacter(m.line - 1, m.column - 1), whose);
    if (hit) {
      hit.measures[measure] = Math.max(hit.measures[measure], Number(pattern.exec(m.message)[1]));
    }
  }
  return found.map(({ name, kind, line, end, measures }) => ({ name, kind, line, end, measures }));
}

function findings(messages) {
  return messages
    .filter((m) => !MEASURED[m.ruleId])
    .map(({ line, column, ruleId, message }) => ({ line, column, rule: ruleId ?? "parse-error", message }));
}

async function linted(eslint, file, text) {
  const [result] = await eslint.lintText(text, { filePath: path.resolve(file) });
  return result.messages;
}

// HEAD's text in a copy of the same name, for its units; linted as if it were the file
async function headSide(ts, eslint, file, text) {
  const dir = mkdtempSync(path.join(os.tmpdir(), "crissp-score-"));
  const copy = path.join(dir, path.basename(file));
  try {
    writeFileSync(copy, text);
    return measured(ts, { at: copy, file, messages: await linted(eslint, file, text) });
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
}

const named = (found, name) => (name ? found.filter((u) => u.name === name) : found);

async function scoredFile(ts, eslint, { file, head }, name) {
  if (name) {
    unit(ts, file, name); // a Refusal naming the ones there are
  }
  const messages = await linted(eslint, file, readFileSync(file, "utf8"));
  const now = measured(ts, { at: file, file, messages });
  const before = head === null ? null : await headSide(ts, eslint, file, head);
  return { file, now: named(now, name), head: before && named(before, name), findings: findings(messages) };
}

export async function scored(ts, eslint, request) {
  const files = [];
  for (const one of request.files) {
    files.push(await scoredFile(ts, eslint, one, request.function ?? null));
  }
  return { files };
}
