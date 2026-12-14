// E11-F10-04: uses, every caller of a component, hook or function through the type checker, with what each passes,
// and the unit's own imports, hooks and API calls (run by lint/refactor_tests.py with the kit's TypeScript).
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import path from "node:path";
import process from "node:process";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { typescript } from "../ts.mjs";
import { facts } from "../uses-facts.mjs";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const SHOP = path.join(HERE, "fixtures", "uses");
const CARD = "src/ui/Card.tsx";

const ask = (file, name) => facts(typescript(), file, name, SHOP);
const where = (found) => found.map(({ file, line, via }) => `${file}:${line} ${via}`);

// covers: E11-F10-04/AC-1 (direct, barrel, renamed, default, lazy, namespace)
test("every use of a component: direct, through a barrel, renamed, default, lazy and a namespace", () => {
  const found = ask(CARD, "Card");
  assert.equal(found.kind, "component");
  assert.deepEqual(where(found.uses), [
    'src/pages/Barrel.tsx:4 import { Card } from "../ui"',
    'src/pages/Default.tsx:4 import TheCard from "../ui/Card"',
    'src/pages/Direct.tsx:4 import { Card } from "../ui/Card"',
    'src/pages/Later.tsx:6 lazy import("../ui/Card") as LazyCard',
    'src/pages/Renamed.tsx:6 import { Card as Tile } from "@/ui"',
    'src/pages/Spaced.tsx:3 import * as ui from "../ui"',
  ]);
  assert.ok(found.uses.every((use) => use.how === "jsx"));
});

// covers: E11-F10-04/AC-2
test("each use's props, a spread as such, children too; and the props no caller passes", () => {
  const found = ask(CARD, "Card");
  const passes = Object.fromEntries(found.uses.map((use) => [path.basename(use.file), use.passes]));
  assert.deepEqual(passes["Direct.tsx"], { title: '"Direct"', tone: '"dark"' });
  assert.deepEqual(passes["Barrel.tsx"], { title: '"Barrel"', children: "inside" });
  assert.deepEqual(passes["Renamed.tsx"], { "...shared": "(spread)" });
  assert.deepEqual(found.props, ["title", "tone", "footer", "onOpen"]);
  assert.deepEqual(found.unpassed, ["footer"]);
});

// covers: E11-F10-04/AC-1 (the imports and re-exports it is used through)
test("where it is imported or re-exported, apart from its uses", () => {
  assert.deepEqual(where(ask(CARD, "Card").importers), [
    'src/pages/Barrel.tsx:1 import { Card } from "../ui"',
    'src/pages/Default.tsx:1 import TheCard from "../ui/Card"',
    'src/pages/Direct.tsx:1 import { Card } from "../ui/Card"',
    'src/pages/Later.tsx:3 lazy import("../ui/Card") as LazyCard',
    'src/pages/Renamed.tsx:1 import { Card as Tile } from "@/ui"',
    'src/pages/Spaced.tsx:1 import * as ui from "../ui"',
    "src/ui/Card.tsx:23 export default Card",
    'src/ui/index.ts:1 export { Card } from "./Card"',
  ]);
});

// covers: E11-F10-04/AC-3 (a query client and the generated client)
test("the component's own imports, hooks and API calls", () => {
  const found = ask(CARD, "Card");
  assert.deepEqual(found.imports, ["@tanstack/react-query", "react", "../api/client", "../orders/useOrders"]);
  assert.deepEqual(found.hooks, ["useState", "useOrders", "useQuery"]);
  assert.deepEqual(found.api, [
    { call: "useQuery({ queryKey: [title], queryFn: () => api.orders.list(title) })", line: 11 },
    { call: "api.orders.list(title)", line: 11 },
  ]);
});

// covers: E11-F10-04/AC-1, AC-2, AC-3 (a hook: its callers' arguments; its hooks and fetch)
test("a hook's callers pass arguments by parameter; a parameter no call reaches is named", () => {
  const found = ask("src/orders/useOrders.ts", "useOrders");
  assert.equal(found.kind, "hook");
  assert.deepEqual(found.uses, [
    { file: CARD, line: 10, via: 'import { useOrders } from "../orders/useOrders"', how: "call", passes: { customer: "title" } },
  ]);
  assert.deepEqual(found.props, ["customer", "page"]);
  assert.deepEqual(found.unpassed, ["page"]);
  assert.deepEqual(found.hooks, ["useState", "useEffect"]);
  assert.deepEqual(found.api, [{ call: "fetch(`/api/orders?customer=${customer}&page=${page}`)", line: 6 }]);
});

// covers: E11-F10-04/AC-4
test("a name used nowhere has no uses and no importers", () => {
  const found = ask("src/ui/Badge.tsx", "Badge");
  assert.deepEqual([found.uses, found.importers, found.imports], [[], [], []]);
  assert.deepEqual(found.unpassed, ["text"]);
});

test("a name that is not there, or a file outside the project, is refused", () => {
  assert.throws(() => ask(CARD, "Missing"), /No function, component or hook Missing .*there are: Card, toggle/);
  assert.throws(() => ask("src/modules.d.ts", "lazy"), /No function, component or hook lazy/);
  assert.throws(() => ask("scripts/seed.ts", "seed"), /scripts\/seed\.ts is not in the project of tsconfig\.json/);
});

// covers: E11-F10-04/AC-4 (as the crissp tool runs it)
test("uses.mjs answers through stdin and stdout, as lib/refactor_node.py runs it", () => {
  const done = spawnSync(process.execPath, [path.join(HERE, "..", "uses.mjs")], {
    cwd: SHOP,
    input: JSON.stringify({ file: "src/ui/Badge.tsx", name: "Badge" }),
    encoding: "utf8",
  });
  assert.equal(done.status, 0, done.stderr);
  assert.deepEqual(JSON.parse(done.stdout).props, ["text"]);
});

// covers: E11-F10-04/AC-1, AC-2 (a plain function: through a renamed re-export behind an export * barrel, and a renamed
// import; each call's arguments by parameter; the parameter no call passes)
test("a plain function: every call through a renamed re-export and a renamed import, with its arguments", () => {
  const found = ask("src/money/price.ts", "price");
  assert.equal(found.kind, "function");
  assert.deepEqual(found.uses, [
    { file: "src/shop/Total.tsx", line: 7, via: 'import { cost } from "."', how: "call", passes: { amount: "amount", currency: '"USD"' } },
    { file: "src/shop/Total.tsx", line: 7, via: 'import { price as raw } from "../money/price"', how: "call", passes: { amount: "3" } },
  ]);
  assert.deepEqual(found.props, ["amount", "currency", "rounding"]);
  assert.deepEqual(found.unpassed, ["rounding"]);
  assert.ok(where(found.importers).includes('src/money/index.ts:1 export { price as cost } from "./price"'));
});
