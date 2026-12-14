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

test("the HEAD side is scored from its text, and one function is asked by name", async () => {
  const [{ now, head }] = (await score({ files: [{ file: "Knot.tsx", head: HEAD }], function: "Knot" })).files;
  assert.deepEqual(now.map((u) => u.name), ["Knot"]);
  assert.deepEqual(head, [
    { name: "Knot", kind: "component", line: 1, end: 6, measures: { ccn: 2, cognitive: 1, nloc: 6, nesting: 1, params: 1, jsx_depth: 0, statements: 3 } },
  ]);
});

test("a function that is not there is refused, naming the ones that are", async () => {
  await assert.rejects(score({ files: [{ file: "Knot.tsx", head: null }], function: "Gone" }), (err) => err instanceof Refusal && /there are: plain, Knot, doubled/.test(err.message));
});

test("a .cjs file has no cognitive complexity or JSX depth in crissp's config; the lint's own findings come along, a disable comment doing nothing (F-176)", async () => {
  const [{ now, findings }] = (await score({ files: [{ file: "plain.cjs", head: null }] })).files;
  assert.deepEqual(now[0].measures, { ccn: 3, cognitive: null, nloc: 8, nesting: 2, params: 2, jsx_depth: null, statements: 4 });
  assert.deepEqual(findings, [{ line: 11, column: 1, rule: "no-undef", message: "'module' is not defined." }]);
});

test("a text without functions has none", async () => {
  const [{ head }] = (await score({ files: [{ file: "Knot.tsx", head: "const x = 1;\n" }] })).files;
  assert.deepEqual(head, []);
});

test("each limit rule says which measure it gives", () => {
  assert.deepEqual(Object.values(MEASURED).map(([measure]) => measure).sort(), ["ccn", "cognitive", "jsx_depth", "nesting", "nloc", "params", "statements"]);
});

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
