// E11-F10-08: the real path check_refactor judges (lib/refactor_check.py): score.mjs on a split against the knot at
// HEAD, with the kit's real TypeScript and ESLint. The split only moved the count around: the hook's judgement
// (lib/touch.py, lib/gaming.py) names part1 and part2 from exactly these units.
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { readFileSync, readdirSync, statSync, mkdirSync, writeFileSync } from "node:fs";
import path from "node:path";
import process from "node:process";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { call, project } from "./tool.mjs";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const FIXTURES = path.join(HERE, "fixtures", "check");

// covers: E11-F10-08/AC-3 (the units the hook judges, from the real score.mjs)
test("a split scored against the knot at HEAD: the knot got simpler, the count went into new functions", () => {
  const head = readFileSync(path.join(FIXTURES, "before.ts"), "utf8");
  const done = spawnSync(process.execPath, [path.join(HERE, "..", "score.mjs")], {
    cwd: FIXTURES,
    input: JSON.stringify({ files: [{ file: "split.ts", head }], function: null }),
    encoding: "utf8",
  });
  assert.equal(done.status, 0, done.stderr);
  const [{ now, head: before, findings }] = JSON.parse(done.stdout).files;
  const ccn = (units) => Object.fromEntries(units.map((u) => [u.name, u.measures.ccn]));
  assert.deepEqual(ccn(before), { price: 4 });
  assert.deepEqual(ccn(now), { part1: 3, part2: 2, price: 2 });
  assert.deepEqual(now.map((u) => u.line), [1, 8, 12]);
  assert.deepEqual(findings, []);
});

// E11-F10-08, reviewed against the acceptance criteria (F-216): check_refactor end to end, through the crissp tool's
// registry with the real TypeScript, ESLint and covered tool. No vitest or jest is installed in any fixture, so the
// tests that cover the changed files are chosen here but not run (AC-1's run is proven with a stand-in runner only).
const BEFORE = readFileSync(path.join(FIXTURES, "before.ts"), "utf8");
const PROJECT = path.join(FIXTURES, "project");
const unchanged = (...files) => Object.fromEntries(files.map((f) => [f, readFileSync(path.join(PROJECT, f), "utf8")]));
const AT_HEAD = {
  "price.ts": BEFORE,
  "plain.ts": "export function same(a: number): number {\n  return a;\n}\n",
  ...unchanged("price.test.ts", "other.ts", "other.test.ts"),
};

test("AC-2, AC-3: the changed files' lint and score against HEAD, and a split into part1 and part2 named as gaming the counter", () => {
  const { text, refused } = call(project(PROJECT, AT_HEAD), "check_refactor", {});
  assert.equal(refused, false, text);
  const lines = text.split("\n");
  assert.equal(lines[0], "check_refactor: 2 files against HEAD");
  const plain = lines.slice(lines.indexOf("plain.ts") + 1, lines.indexOf("price.ts"));
  assert.ok(plain.some((l) => /^ {2}went up: same complexity 1 → 3/.test(l)), text);
  assert.ok(plain.some((l) => /^ {2}lint: 2:\d+ no-nested-ternary/.test(l)), text);
  const price = lines.slice(lines.indexOf("price.ts") + 1);
  assert.ok(price.some((l) => /gamed: price\.ts::part1 /.test(l)), text);
  assert.ok(price.some((l) => /gamed: price\.ts::part2 /.test(l)), text);
  assert.match(lines.at(-1), /^not done: .*2 gamed/);
});

test("AC-1: the tests chosen are those that cover the changed files, never the others", () => {
  const { text } = call(project(PROJECT, AT_HEAD), "check_refactor", {});
  assert.match(text, /^ {2}price\.test\.ts: no vitest or jest in a package\.json above it$/m);
  assert.doesNotMatch(text, /other\.test\.ts/);
});

test("AC-1: a file named is checked alone, and its covering test chosen", () => {
  const { text } = call(project(PROJECT, AT_HEAD), "check_refactor", { files: ["price.ts"] });
  assert.equal(text.split("\n")[0], "check_refactor: 1 files against HEAD");
  assert.doesNotMatch(text, /plain\.ts/);
  assert.match(text, /^ {2}price\.test\.ts: no vitest or jest/m);
});

test("AC-3: a numbered copy beside the function is gaming too; a split into well-named functions is not", () => {
  const copy = call(project(path.join(FIXTURES, "copy"), { "price.ts": BEFORE }), "check_refactor", {}).text;
  assert.match(copy, /gamed: price\.ts::price2 /);
  const named = call(project(path.join(FIXTURES, "named"), { "price.ts": BEFORE }), "check_refactor", {}).text;
  assert.doesNotMatch(named, /gamed/);
  assert.match(named, /price\.ts: nothing went up, nothing over, the lint is clean/);
});

function snapshot(root) {
  const files = {};
  const walk = (folder) => {
    for (const entry of readdirSync(folder, { withFileTypes: true })) {
      const where = path.join(folder, entry.name);
      if (entry.isDirectory()) {
        walk(where);
      } else {
        files[path.relative(root, where)] = [readFileSync(where, "utf8"), statSync(where).mtimeMs];
      }
    }
  };
  walk(root);
  return files;
}

test("AC-4: it changes nothing: not the certificate, not a baseline, not git, not an ignored file", () => {
  const root = project(PROJECT, { ...AT_HEAD, ".gitignore": "crissp/testsuite/results/\n" });
  const testsuite = path.join(root, "crissp", "testsuite");
  mkdirSync(path.join(testsuite, "results"), { recursive: true });
  writeFileSync(path.join(testsuite, "results", "release.json"), '{"commit": "abc", "green": true}\n');
  for (const baseline of ["quality-baseline.json", "lint-baseline.json", "coverage-baseline.json"]) {
    writeFileSync(path.join(testsuite, baseline), "{}\n");
  }
  const before = snapshot(root);
  call(root, "check_refactor", {});
  call(root, "check_refactor", { files: ["price.ts"] });
  assert.deepEqual(snapshot(root), before);
});
