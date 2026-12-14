// E11-F10-01: what every refactor script shares, with the kit's real TypeScript (run by lint/refactor_tests.py).
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import os from "node:os";
import path from "node:path";
import process from "node:process";
import { Readable, Writable } from "node:stream";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { Refusal, kindOf, project, serve, typescript, unit, units } from "../ts.mjs";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ORDERS = path.join(HERE, "fixtures", "Orders.tsx");

const brief = (found) => found.map(({ name, kind, start, end }) => [name, kind, start, end]);

// covers: E11-F10-01/AC-3
test("a file's functions, components and hooks, with their lines, in order", () => {
  assert.deepEqual(brief(units(typescript(), ORDERS)), [
    ["total", "function", 3, 5],
    ["useOrders", "hook", 7, 11],
    ["add", "function", 9, 9],
    ["Row", "component", 13, 15],
    ["Field", "component", 17, 17],
    ["Orders", "component", 19, 22],
    ["load", "function", 25, 27],
  ]);
});

// covers: E11-F10-01/AC-3
test("one is found by name, with its function node", () => {
  const ts = typescript();
  const found = unit(ts, ORDERS, "Row");
  assert.equal(found.kind, "component");
  assert.ok(ts.isFunctionExpression(found.node));
  assert.throws(() => unit(ts, ORDERS, "Missing"), (err) => err instanceof Refusal && /there are: total, useOrders/.test(err.message));
});

// covers: E11-F10-01/AC-3
test("a name says its kind", () => {
  assert.deepEqual(["useX", "use2", "user", "Page", "page"].map(kindOf), ["hook", "hook", "function", "component", "function"]);
});

// covers: E11-F10-01/AC-2
test("the compiler is the kit's, and without the kit it says so", () => {
  assert.match(typescript().version, /^\d+\.\d+/);
  assert.throws(() => typescript(""), /CRISSP_KIT is not set/);
});

function written() {
  const out = { text: "" };
  out.stream = new Writable({
    write(chunk, _encoding, done) {
      out.text += chunk;
      done();
    },
  });
  return out;
}

// covers: E11-F10-01/AC-2 (a JSON request in, a JSON answer out)
test("serve answers the request, and a refusal as its error", async () => {
  const out = written();
  await serve(({ n }) => ({ twice: n * 2 }), Readable.from(['{"n":', "2}"]), out.stream);
  assert.deepEqual(JSON.parse(out.text), { twice: 4 });
  const refused = written();
  await serve(() => {
    throw new Refusal("no such file");
  }, Readable.from([]), refused.stream);
  assert.deepEqual(JSON.parse(refused.text), { error: "no such file" });
  await assert.rejects(serve(() => {
    throw new TypeError("a bug");
  }, Readable.from([]), written().stream), TypeError);
});

// covers: E11-F10-01/AC-2, AC-3
test("units.mjs answers through stdin and stdout, as lib/refactor_node.py runs it", () => {
  const done = spawnSync(process.execPath, [path.join(HERE, "..", "units.mjs")], {
    cwd: path.join(HERE, "fixtures"),
    input: JSON.stringify({ file: "Orders.tsx" }),
    encoding: "utf8",
  });
  assert.equal(done.status, 0, done.stderr);
  assert.deepEqual(JSON.parse(done.stdout).units.map((u) => u.name), ["total", "useOrders", "add", "Row", "Field", "Orders", "load"]);
});

// covers: E11-F10-01 (no criterion: what move and extract stand on, E11-F10-07/AC-1)
test("the project a file is in: its tsconfig, its files and their imports through its paths", () => {
  const ts = typescript();
  const shop = path.join(HERE, "fixtures", "shop");
  const found = project(ts, path.join(shop, "src", "App.tsx"));
  assert.equal(found.config, path.join(shop, "tsconfig.json"));
  assert.deepEqual(found.files.map((f) => path.relative(shop, f)).sort(), ["src/App.tsx", "src/ui/Button.tsx", "src/ui/index.ts"]);
  const app = found.program.getSourceFile(path.join(shop, "src", "App.tsx"));
  const target = ts.resolveModuleName("@ui/Button", app.fileName, found.options, ts.sys).resolvedModule;
  assert.equal(target.resolvedFileName, path.join(shop, "src", "ui", "Button.tsx"));
});

// covers: E11-F10-01 (no criterion: what move and extract stand on)
test("a file with no tsconfig above it is a project of its own", () => {
  const ts = typescript();
  const found = project(ts, ORDERS);
  assert.equal(found.config, null);
  assert.deepEqual(found.files, [ORDERS]);
  assert.ok(found.program.getSourceFile(ORDERS));
});

// E11-F10-01, reviewed against the acceptance criteria (F-216).
const KIT = path.join(HERE, "..", "..");

test("AC-2: the compiler reached is the one the kit pins", () => {
  const pinned = JSON.parse(readFileSync(path.join(KIT, "package.json"), "utf8")).devDependencies.typescript;
  assert.equal(typescript().version, pinned);
});

test("AC-3: a .ts file's functions and hooks, an arrow component in a .tsx, each found by name with its lines", () => {
  const where = mkdtempSync(path.join(os.tmpdir(), "crissp-ts-"));
  const plain = path.join(where, "plain.ts");
  writeFileSync(plain, "export function price(a: number): number {\n  return a;\n}\n\nexport const useCart = () => {\n  return [];\n};\n");
  assert.deepEqual(brief(units(typescript(), plain)), [["price", "function", 1, 3], ["useCart", "hook", 5, 7]]);
  const found = unit(typescript(), ORDERS, "Field");
  assert.deepEqual([found.name, found.kind, found.start, found.end], ["Field", "component", 17, 17]);
});

function lintStep(tests) {
  const call = "import os, sys; from pathlib import Path; sys.path.insert(0, sys.argv[1]); import refactor_tests; sys.exit(refactor_tests.main(dict(os.environ), tests=Path(sys.argv[2])))";
  const lint = path.join(KIT, "..", "lint");
  const env = { ...process.env };
  delete env.NODE_TEST_CONTEXT; // as lint.sh runs it, not from inside a node test (which would skip every file)
  return spawnSync(process.env.CRISSP_PYTHON || "python3", ["-c", call, lint, tests], { encoding: "utf8", env });
}

test("AC-4: the lint step runs every refactor test with the real compiler, and is red when one fails", () => {
  const where = mkdtempSync(path.join(os.tmpdir(), "crissp-step-"));
  const ts = JSON.stringify(path.join(HERE, "..", "ts.mjs"));
  writeFileSync(path.join(where, "a.test.mjs"), `import { test } from "node:test";\nimport assert from "node:assert/strict";\nimport { typescript } from ${ts};\ntest("real", () => assert.match(typescript().version, /^\\d/));\n`);
  const green = lintStep(where);
  assert.equal(green.status, 0, green.stdout + green.stderr);
  assert.match(green.stdout, /ok: the refactor tools' TypeScript side, 1 test files/);
  writeFileSync(path.join(where, "b.test.mjs"), `import { test } from "node:test";\nimport assert from "node:assert/strict";\nimport { typescript } from ${ts};\ntest("red", () => assert.equal(typescript().version, "0.0.0"));\n`);
  const red = lintStep(where);
  assert.equal(red.status, 1, red.stdout + red.stderr);
  assert.match(red.stdout, /FAILED: the refactor tools' TypeScript side/);
});
