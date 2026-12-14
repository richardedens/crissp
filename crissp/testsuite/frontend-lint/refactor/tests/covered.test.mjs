// E11-F10-03: covered's TypeScript side, with the kit's real TypeScript (run by lint/refactor_tests.py), over a fixture
// project: a component its test imports directly, one through a barrel, one through a tsconfig path alias, one no test
// imports, and pages the router renders.
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import path from "node:path";
import process from "node:process";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { isTest, reaching } from "../covered-graph.mjs";
import { reach } from "../covered-reach.mjs";
import { fileRoute, screens } from "../covered-routes.mjs";
import { typescript } from "../ts.mjs";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const SHOP = path.join(HERE, "fixtures", "covered");

function asked(file, fn) {
  const request = { file };
  request["function"] = fn;
  return reach(typescript(), request, SHOP);
}

// covers: E11-F10-03/AC-1 (directly)
test("a test that imports the file directly, with nothing between", () => {
  assert.deepEqual(asked("src/components/Direct.tsx").tests, [{ test: "src/components/Direct.test.tsx", via: [] }]);
});

// covers: E11-F10-03/AC-1 (through a barrel, with the path between)
test("a test outside the tsconfig's include, through a barrel file", () => {
  assert.deepEqual(asked("src/components/Barrelled.tsx").tests, [
    { test: "tests/Barrelled.spec.tsx", via: ["src/components/index.ts"] },
  ]);
});

// covers: E11-F10-03/AC-1 (through a path alias)
test("a test under __tests__, through the tsconfig's path alias", () => {
  assert.deepEqual(asked("src/components/Aliased.tsx").tests, [{ test: "src/__tests__/aliased.tsx", via: [] }]);
});

// covers: E11-F10-03/AC-4 (the TypeScript side: no test, no route)
test("no test imports it, no route renders it", () => {
  const found = asked("src/components/Lonely.tsx");
  assert.deepEqual([found.tests, found.routes], [[], []]);
  assert.deepEqual(found.screens, ["lonely"]);
});

// covers: E11-F10-03/AC-2 (its routes and screen, from the code)
test("the routes that render it: a Route element through an alias and a renamed import, a lazy Component", () => {
  const orders = asked("src/pages/OrdersPage.tsx");
  assert.deepEqual(orders.routes, [{ route: "/orders", from: "src/router.tsx" }]);
  assert.deepEqual(orders.screens, ["orders"]);
  assert.deepEqual(asked("src/pages/OrderDetail.tsx").routes, [{ route: "/orders/:id", from: "src/router.tsx" }]);
  assert.deepEqual(asked("src/pages/About.tsx").routes, [{ route: "/about", from: "src/router.tsx" }]);
});

// covers: E11-F10-03/AC-3 (the function's lines, which the coverage report is read for)
test("a function is named with its lines, the file's when none is asked", () => {
  const found = asked("src/pages/OrdersPage.tsx", "total");
  assert.deepEqual(found.unit, { name: "total", start: 1, end: 3 });
  assert.equal(found.file, "src/pages/OrdersPage.tsx");
  assert.equal(asked("src/pages/OrdersPage.tsx").unit, null);
  assert.throws(() => asked("src/pages/OrdersPage.tsx", "missing"), /there are: total, OrdersPage/);
  assert.throws(() => asked("src/nothing.tsx"), /No file src\/nothing\.tsx/);
});

test("what a test file is called", () => {
  const names = ["a.test.tsx", "src/a.spec.js", "src/__tests__/a.ts", "src/a.tsx", "src/testing.ts", "src/a.test-utils.ts"];
  assert.deepEqual(names.map(isTest), [true, true, true, false, false, false]);
});

// covers: E11-F10-03/AC-1 (the path between: the shortest, from the test's side)
test("the chain is the shortest, from the test to the file, and a test is not followed further", () => {
  const graph = new Map([
    ["file", new Set(["barrel", "t1.test.ts"])],
    ["barrel", new Set(["index", "t2.test.ts"])],
    ["index", new Set(["t3.test.ts", "t2.test.ts"])],
    ["t1.test.ts", new Set(["t4.test.ts"])],
  ]);
  const found = reaching(graph, "file", isTest);
  assert.deepEqual(found.tests, [
    { test: "t1.test.ts", via: [] },
    { test: "t2.test.ts", via: ["barrel"] },
    { test: "t3.test.ts", via: ["index", "barrel"] },
  ]);
  assert.deepEqual([...found.reached].sort(), ["barrel", "file", "index", "t1.test.ts", "t2.test.ts", "t3.test.ts"]);
});

// covers: E11-F10-03/AC-2 (a file route)
test("a Next.js file route", () => {
  const cases = {
    "app/page.tsx": "/",
    "app/orders/[id]/page.tsx": "/orders/[id]",
    "src/app/(shop)/cart/page.tsx": "/cart",
    "app/orders/layout.tsx": null,
    "pages/index.tsx": "/",
    "pages/orders/index.tsx": "/orders",
    "src/pages/orders/[id].tsx": "/orders/[id]",
    "pages/_app.tsx": null,
    "src/components/Button.tsx": null,
  };
  assert.deepEqual(Object.keys(cases).map(fileRoute), Object.values(cases));
});

// covers: E11-F10-03/AC-2 (its screens)
test("the screens a file is: its PascalCase name and its components, without Page, Screen or View", () => {
  assert.deepEqual(screens("src/OrderDetailsPage.tsx", ["OrderDetailsPage", "Row"]), ["order-details", "row"]);
  assert.deepEqual(screens("src/index.tsx", ["CartScreen"]), ["cart"]);
  assert.deepEqual(screens("src/useOrders.ts", []), []);
});

// covers: E11-F10-03/AC-1 (as the crissp tool runs it)
test("covered.mjs answers through stdin and stdout, as lib/refactor_node.py runs it", () => {
  const done = spawnSync(process.execPath, [path.join(HERE, "..", "covered.mjs")], {
    cwd: SHOP,
    input: JSON.stringify({ file: "src/components/Direct.tsx" }),
    encoding: "utf8",
  });
  assert.equal(done.status, 0, done.stderr);
  const answer = JSON.parse(done.stdout);
  assert.deepEqual(answer.tests, [{ test: "src/components/Direct.test.tsx", via: [] }]);
  assert.ok(answer.scanned >= 12);
});

// covers: E11-F10-03/AC-1 (through others: two modules between, a barrel's export * and the component that renders it)
test("a test two modules away: through a barrel's export * and the component that renders the file", () => {
  assert.deepEqual(asked("src/widgets/Deep.tsx").tests, [
    { test: "tests/Panel.spec.tsx", via: ["src/widgets/index.ts", "src/widgets/Panel.tsx"] },
  ]);
  assert.deepEqual(asked("src/widgets/Panel.tsx").tests, [{ test: "tests/Panel.spec.tsx", via: ["src/widgets/index.ts"] }]);
});

// covers: E11-F10-03/AC-4 (a function no test reaches: no tests, so the crissp tool answers "none: pin it first")
test("a function of a file no test imports is reached by none", () => {
  const found = asked("src/components/Lonely.tsx", "Lonely");
  assert.deepEqual([found.unit, found.tests], [{ name: "Lonely", start: 1, end: 3 }, []]);
});
