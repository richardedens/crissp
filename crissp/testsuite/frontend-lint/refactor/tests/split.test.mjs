// E11-F10-06: split proposes where a function or component divides by responsibility, with the kit's real TypeScript.
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { cpSync, mkdtempSync, readdirSync, readFileSync, rmSync } from "node:fs";
import os from "node:os";
import path from "node:path";
import process from "node:process";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { propose } from "../split-propose.mjs";
import { measure } from "../split-score.mjs";
import { typescript, unit } from "../ts.mjs";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const FIXTURES = path.join(HERE, "fixtures", "split");
const at = (file) => path.join(FIXTURES, file);
const brief = ({ kind, name, lines, inputs, outputs }) => ({ kind, name, lines, inputs, outputs });

// covers: E11-F10-06/AC-1, AC-2, AC-3 (hook, API call, helper, sub-component; inputs and outputs; scores)
test("a component divides into its hook, its API call, a pure helper and its list item", () => {
  const found = propose(typescript(), at("Shop.tsx"), "Shop");
  assert.deepEqual(found.groups.map(brief), [
    { kind: "hook", name: "useOrders", lines: [6, 17], inputs: ["customer"], outputs: ["orders", "loading", "reload"] },
    { kind: "api", name: "fetchOrders", lines: [10, 11], inputs: ["customer"], outputs: ["response"] },
    { kind: "helper", name: "computeTotal", lines: [19, 22], inputs: ["orders"], outputs: ["total"] },
    { kind: "component", name: "OrderItem", lines: [30, 33], inputs: ["order", "onPick"], outputs: ["<li>"] },
  ]);
  assert.equal(found.one, null);
  assert.deepEqual(found.unit, { name: "Shop", kind: "component", lines: [5, 40], score: found.unit.score });
  assert.deepEqual(found.groups[2].score, { complexity: 2, cognitive: 2, lines: 6 });
  assert.ok(found.rest.score.lines < found.unit.score.lines - 15, JSON.stringify(found.rest));
  assert.ok(found.rest.score.complexity < found.unit.score.complexity);
});

// covers: E11-F10-06/AC-4
test("a tangle whose statements all share their values stays one, and says why", () => {
  const found = propose(typescript(), at("settle.ts"), "settle");
  assert.deepEqual(found.groups, []);
  assert.match(found.one, /share balance, carried, rounds/);
  assert.deepEqual(found.rest.score, found.unit.score);
});

// covers: E11-F10-06/AC-1, AC-2 (pure helpers by the values they make)
test("a plain function divides into the pure helpers its separate values make; a one-liner stays", () => {
  const found = propose(typescript(), at("report.ts"), "report");
  assert.deepEqual(found.groups.map(brief), [
    { kind: "helper", name: "computeUnique", lines: [2, 4], inputs: ["rows"], outputs: ["unique"] },
    { kind: "helper", name: "computeSum", lines: [5, 10], inputs: ["rows"], outputs: ["sum"] },
  ]);
  assert.equal(found.one, null);
});

// covers: E11-F10-06/AC-1, AC-2 (a hook in blocks of lines; what it gives back)
test("a hook whose statements are not one block names each block of lines; what it gives back is its output", () => {
  const found = propose(typescript(), at("Counter.tsx"), "Counter");
  assert.deepEqual(found.groups.map(brief), [
    { kind: "hook", name: "useCount", lines: [[4, 4], [6, 6]], inputs: ["step"], outputs: ["count", "add"] },
  ]);
});

// covers: E11-F10-06/AC-4 (nothing stands apart, and why)
test("a component that only renders has nothing that stands apart", () => {
  const found = propose(typescript(), at("Plain.tsx"), "Badge");
  assert.deepEqual(found.groups, []);
  assert.match(found.one, /nothing in Badge stands apart/);
});

// covers: E11-F10-06/AC-1 (a query is an API call)
test("a query in a hook is an API call of its own, the fetch inside it not twice", () => {
  const found = propose(typescript(), at("useCart.ts"), "useCart");
  assert.deepEqual(found.groups.map(brief), [
    { kind: "api", name: "useCartsQuery", lines: [4, 4], inputs: ["owner"], outputs: ["data"] },
  ]);
  assert.equal(found.one, null);
});

// covers: E11-F10-06/AC-3 (the score, and what is left when a part moves)
test("the score counts branches, nesting and code lines, and leaves out what moves", () => {
  const ts = typescript();
  const { node } = unit(ts, at("settle.ts"), "settle");
  const whole = measure(ts, node.getSourceFile(), { roots: [node] });
  assert.deepEqual(whole, { complexity: 5, cognitive: 6, lines: 14 });
  const loop = node.body.statements[3];
  const without = measure(ts, node.getSourceFile(), { roots: [node], skip: [loop] });
  assert.deepEqual(without, { complexity: 2, cognitive: 1, lines: 10 });
});

// covers: E11-F10-06/AC-1 (as the crissp tool runs it)
test("split.mjs answers through stdin and stdout, a refusal as its error", () => {
  const ask = (request) => {
    const done = spawnSync(process.execPath, [path.join(HERE, "..", "split.mjs")], {
      cwd: FIXTURES,
      input: JSON.stringify(request),
      encoding: "utf8",
    });
    assert.equal(done.status, 0, done.stderr);
    return JSON.parse(done.stdout);
  };
  assert.deepEqual(ask({ file: "Shop.tsx", name: "Shop" }).groups.map((g) => g.name), ["useOrders", "fetchOrders", "computeTotal", "OrderItem"]);
  assert.match(ask({ file: "Shop.tsx", name: "Cart" }).error, /No function, component or hook Cart/);
});

const isScore = (score) => ["complexity", "cognitive", "lines"].every((key) => Number.isInteger(score[key]) && score[key] >= 0);

// covers: E11-F10-06/AC-3 (every part and the remainder has an estimated score; the remainder is never more than the whole)
test("every part and what is left has its estimated score, and what is left is never more than the whole", () => {
  for (const [file, name] of [["Shop.tsx", "Shop"], ["report.ts", "report"], ["Counter.tsx", "Counter"], ["useCart.ts", "useCart"]]) {
    const found = propose(typescript(), at(file), name);
    assert.ok(found.groups.length > 0, name);
    assert.ok(found.groups.every((group) => isScore(group.score)), JSON.stringify(found.groups));
    assert.ok(isScore(found.rest.score) && isScore(found.unit.score), name);
    assert.ok(found.rest.score.lines <= found.unit.score.lines, `${name}: ${JSON.stringify(found.rest)}`);
  }
});

// every file under a folder with its content
function contents(dir) {
  const found = {};
  for (const entry of readdirSync(dir, { recursive: true, withFileTypes: true })) {
    if (entry.isFile()) {
      const file = path.join(entry.parentPath, entry.name);
      found[path.relative(dir, file)] = readFileSync(file, "utf8");
    }
  }
  return found;
}

// covers: E11-F10-06/AC-5 (the real split.mjs, in a copy of the fixtures: not one file added or changed)
test("split writes nothing: the files are the same after a proposal", () => {
  const copy = mkdtempSync(path.join(os.tmpdir(), "crissp-split-"));
  try {
    cpSync(FIXTURES, copy, { recursive: true });
    const before = contents(copy);
    for (const [file, name] of [["Shop.tsx", "Shop"], ["settle.ts", "settle"]]) {
      const done = spawnSync(process.execPath, [path.join(HERE, "..", "split.mjs")], {
        cwd: copy,
        input: JSON.stringify({ file, name }),
        encoding: "utf8",
      });
      assert.equal(done.status, 0, done.stderr);
      assert.equal(JSON.parse(done.stdout).unit.name, name);
    }
    assert.deepEqual(contents(copy), before);
  } finally {
    rmSync(copy, { recursive: true, force: true });
  }
});
