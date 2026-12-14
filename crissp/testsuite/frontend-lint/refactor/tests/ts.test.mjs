// E11-F10-01: what every refactor script shares, with the kit's real TypeScript (run by lint/refactor_tests.py).
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import path from "node:path";
import process from "node:process";
import { Readable, Writable } from "node:stream";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { Refusal, kindOf, project, serve, typescript, unit, units } from "../ts.mjs";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ORDERS = path.join(HERE, "fixtures", "Orders.tsx");

const brief = (found) => found.map(({ name, kind, start, end }) => [name, kind, start, end]);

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

test("one is found by name, with its function node", () => {
  const ts = typescript();
  const found = unit(ts, ORDERS, "Row");
  assert.equal(found.kind, "component");
  assert.ok(ts.isFunctionExpression(found.node));
  assert.throws(() => unit(ts, ORDERS, "Missing"), (err) => err instanceof Refusal && /there are: total, useOrders/.test(err.message));
});

test("a name says its kind", () => {
  assert.deepEqual(["useX", "use2", "user", "Page", "page"].map(kindOf), ["hook", "hook", "function", "component", "function"]);
});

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

test("units.mjs answers through stdin and stdout, as lib/refactor_node.py runs it", () => {
  const done = spawnSync(process.execPath, [path.join(HERE, "..", "units.mjs")], {
    cwd: path.join(HERE, "fixtures"),
    input: JSON.stringify({ file: "Orders.tsx" }),
    encoding: "utf8",
  });
  assert.equal(done.status, 0, done.stderr);
  assert.deepEqual(JSON.parse(done.stdout).units.map((u) => u.name), ["total", "useOrders", "add", "Row", "Field", "Orders", "load"]);
});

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

test("a file with no tsconfig above it is a project of its own", () => {
  const ts = typescript();
  const found = project(ts, ORDERS);
  assert.equal(found.config, null);
  assert.deepEqual(found.files, [ORDERS]);
  assert.ok(found.program.getSourceFile(ORDERS));
});
