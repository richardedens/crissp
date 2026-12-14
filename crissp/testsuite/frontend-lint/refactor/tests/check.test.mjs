// E11-F10-08: the real path check_refactor judges (lib/refactor_check.py): score.mjs on a split against the knot at
// HEAD, with the kit's real TypeScript and ESLint. The split only moved the count around: the hook's judgement
// (lib/touch.py, lib/gaming.py) names part1 and part2 from exactly these units.
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { readFileSync } from "node:fs";
import path from "node:path";
import process from "node:process";
import { test } from "node:test";
import { fileURLToPath } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const FIXTURES = path.join(HERE, "fixtures", "check");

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
