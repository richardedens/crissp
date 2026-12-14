// E11-F10-02: the scores of a file's functions, now and at HEAD, from the kit's ESLint with crissp's config (run by
// lint/refactor_tests.py with the kit's real TypeScript and ESLint).
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { readFileSync } from "node:fs";
import path from "node:path";
import process from "node:process";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { Refusal, typescript } from "../ts.mjs";
import { MEASURED, linter, scored } from "../scores.mjs";
import { call, project } from "./tool.mjs";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const FIXTURES = path.join(HERE, "fixtures", "score");
const HEAD = "export function Knot({ on }: { on: boolean }) {\n  if (on) {\n    return 1;\n  }\n  return 0;\n}\n";

const byName = (found) => Object.fromEntries(found.map((u) => [u.name, u]));

async function score(request) {
  const before = process.cwd();
  process.chdir(FIXTURES);
  try {
    return await scored(typescript(), linter(), request);
  } finally {
    process.chdir(before);
  }
}

// covers: E11-F10-02/AC-1 (the numbers, from the real ESLint)
test("every function gets every measure, the ones within the limits too", async () => {
  const [{ file, now, head, findings }] = (await score({ files: [{ file: "Knot.tsx", head: null }] })).files;
  assert.equal(file, "Knot.tsx");
  assert.equal(head, null);
  assert.deepEqual(findings, []);
  const units = byName(now);
  // a callback handed to a call is a unit of ts.mjs too (as memo(…) is): doubled
  assert.deepEqual(Object.keys(units), ["plain", "Knot", "doubled"]);
  assert.deepEqual(units.plain, {
    name: "plain",
    kind: "function",
    line: 1,
    end: 3,
    measures: { ccn: 1, cognitive: 0, nloc: 3, nesting: 0, params: 2, jsx_depth: 0, statements: 1 },
  });
  assert.equal(units.Knot.kind, "component");
  assert.deepEqual([units.Knot.line, units.Knot.end], [5, 25]);
  // the callback's ternary is the callback's complexity (a function of its own), never Knot's
  assert.deepEqual(units.Knot.measures, { ccn: 5, cognitive: 7, nloc: 21, nesting: 3, params: 1, jsx_depth: 4, statements: 6 });
  assert.deepEqual(units.doubled.measures, { ccn: 2, cognitive: 1, nloc: 1, nesting: 0, params: 1, jsx_depth: 0, statements: 0 });
});

// covers: E11-F10-02/AC-1, AC-2
test("the HEAD side is scored from its text, and one function is asked by name", async () => {
  const [{ now, head }] = (await score({ files: [{ file: "Knot.tsx", head: HEAD }], function: "Knot" })).files;
  assert.deepEqual(now.map((u) => u.name), ["Knot"]);
  assert.deepEqual(head, [
    { name: "Knot", kind: "component", line: 1, end: 6, measures: { ccn: 2, cognitive: 1, nloc: 6, nesting: 1, params: 1, jsx_depth: 0, statements: 3 } },
  ]);
});

// covers: E11-F10-02/AC-3
test("a function that is not there is refused, naming the ones that are", async () => {
  await assert.rejects(score({ files: [{ file: "Knot.tsx", head: null }], function: "Gone" }), (err) => err instanceof Refusal && /there are: plain, Knot, doubled/.test(err.message));
});

// covers: E11-F10-02/AC-1 (JavaScript too)
test("a .cjs file has no cognitive complexity or JSX depth in crissp's config; the lint's own findings come along, a disable comment doing nothing (F-176)", async () => {
  const [{ now, findings }] = (await score({ files: [{ file: "plain.cjs", head: null }] })).files;
  assert.deepEqual(now[0].measures, { ccn: 3, cognitive: null, nloc: 8, nesting: 2, params: 2, jsx_depth: null, statements: 4 });
  assert.deepEqual(findings, [{ line: 11, column: 1, rule: "no-undef", message: "'module' is not defined." }]);
});

// covers: E11-F10-02/AC-2
test("a text without functions has none", async () => {
  const [{ head }] = (await score({ files: [{ file: "Knot.tsx", head: "const x = 1;\n" }] })).files;
  assert.deepEqual(head, []);
});

// covers: E11-F10-02/AC-1
test("each limit rule says which measure it gives", () => {
  assert.deepEqual(Object.values(MEASURED).map(([measure]) => measure).sort(), ["ccn", "cognitive", "jsx_depth", "nesting", "nloc", "params", "statements"]);
});

// covers: E11-F10-02/AC-1, AC-3 (the script as lib/refactor_node.py runs it)
test("score.mjs answers through stdin and stdout, as lib/refactor_node.py runs it", () => {
  const done = spawnSync(process.execPath, [path.join(HERE, "..", "score.mjs")], {
    cwd: FIXTURES,
    input: JSON.stringify({ files: [{ file: "Knot.tsx", head: readFileSync(path.join(FIXTURES, "Knot.tsx"), "utf8") }], function: "plain" }),
    encoding: "utf8",
  });
  assert.equal(done.status, 0, done.stderr);
  const [answer] = JSON.parse(done.stdout).files;
  assert.deepEqual([answer.now[0].measures.params, answer.head[0].measures.params], [2, 2]);
  const refused = spawnSync(process.execPath, [path.join(HERE, "..", "score.mjs")], {
    cwd: FIXTURES,
    input: JSON.stringify({ files: [{ file: "Knot.tsx", head: null }], function: "Gone" }),
    encoding: "utf8",
  });
  assert.match(JSON.parse(refused.stdout).error, /No function, component or hook Gone/);
});

// E11-F10-02, reviewed against the acceptance criteria (F-216): the tool end to end, through the crissp tool's registry
// with the real TypeScript and ESLint, on a planted component and function past each of crissp's limits.
const PLANTED = path.join(FIXTURES, "planted");
const KNOT_AT_HEAD = "export function knot(a: number): number {\n  return a;\n}\n";

test("AC-1, AC-2: every measure of one function, its limit, whether it is over, and HEAD's number beside it", () => {
  const root = project(PLANTED, { "Planted.tsx": KNOT_AT_HEAD });
  const { text, refused } = call(root, "score", { file: "Planted.tsx", function: "knot" });
  assert.equal(refused, false, text);
  const [first, ...rows] = text.split("\n");
  assert.equal(first, "knot (function, Planted.tsx:3-81): over the limits on complexity, cognitive, lines, nesting, parameters, statements");
  const row = Object.fromEntries(rows.map((r) => [r.slice(0, 14).trim(), r.slice(14).trim().split(/\s+/)]));
  assert.deepEqual(Object.keys(row), ["complexity", "cognitive", "lines", "nesting", "parameters", "JSX depth", "statements"]);
  assert.deepEqual(row.complexity.slice(1, 5), ["HEAD", "1", "limit", "10"]);
  assert.equal(row.complexity[5], "over,");
  assert.deepEqual(row.parameters, ["5", "HEAD", "1", "limit", "4", "over,", "up", "4"]);
  assert.deepEqual(row.nesting, ["4", "HEAD", "0", "limit", "3", "over,", "up", "4"]);
  assert.deepEqual(row["JSX depth"], ["0", "HEAD", "0", "limit", "5"]);
  for (const over of ["complexity", "cognitive", "lines", "nesting", "parameters", "statements"]) {
    assert.ok(Number(row[over][0]) > Number(row[over][4]), `${over} is past its limit`);
  }
});

test("AC-1, AC-2: every function in the file, worst first; one new since HEAD is said so, and a component has its own line limit", () => {
  const root = project(PLANTED, { "Planted.tsx": KNOT_AT_HEAD });
  const { text } = call(root, "score", { file: "Planted.tsx" });
  const [first, knot, deep] = text.split("\n");
  assert.equal(first, "score Planted.tsx: 2 functions, 2 over the limits, worst first (name one for all its measures)");
  assert.match(knot, /^- knot \(function, 3-81\): over: complexity \d+ > 10 \(HEAD 1\), cognitive \d+ > 10 \(HEAD 0\), lines \d+ > 50 \(HEAD 3\), nesting 4 > 3 \(HEAD 0\), parameters 5 > 4 \(HEAD 1\), statements \d+ > 50 \(HEAD 1\)$/);
  assert.equal(deep, "- Deep (component, 83-238): over: lines 156 > 150, JSX depth 6 > 5");
  const one = call(root, "score", { file: "Planted.tsx", function: "Deep" }).text;
  assert.match(one.split("\n")[0], /over the limits on lines, JSX depth; new since HEAD$/);
});

test("AC-2: a file not at HEAD has no HEAD side", () => {
  const root = project(PLANTED);
  const { text } = call(root, "score", { file: "Planted.tsx", function: "knot" });
  assert.match(text.split("\n")[0], /; a new file, no HEAD side$/);
  assert.ok(text.split("\n").slice(1).every((r) => / new /.test(r)), text);
});

test("AC-3: a function that does not exist is an answer naming the ones that do", () => {
  const root = project(PLANTED);
  const { text, refused } = call(root, "score", { file: "Planted.tsx", function: "Gone" });
  assert.equal(refused, true);
  assert.match(text, /Gone/);
  assert.match(text, /there are: knot, Deep/);
});

test("AC-4: one file in about a second once the kit is installed (the whole call, Python and Node.js started)", () => {
  const root = project(PLANTED, { "Planted.tsx": KNOT_AT_HEAD });
  call(root, "score", { file: "Planted.tsx" }); // warm the file system cache, as an agent's second call is
  const { seconds } = call(root, "score", { file: "Planted.tsx" });
  assert.ok(seconds < 3, `score took ${seconds.toFixed(2)} s for one file`);
});
