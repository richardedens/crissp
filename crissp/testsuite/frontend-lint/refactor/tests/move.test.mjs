// E11-F10-07: move a file and extract a function, component, hook or type, through TypeScript's language service, with
// the kit's real TypeScript (run by lint/refactor_tests.py). The scripts only answer edits and texts; what writes them
// is lib/refactor_move.py. A test that writes copies its fixture to a temporary folder first.
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { cpSync, mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import os from "node:os";
import path from "node:path";
import process from "node:process";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { Refusal, project, typescript } from "../ts.mjs";
import { applied, moved } from "../move-edits.mjs";
import { extracted } from "../extract-edits.mjs";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const FIXTURES = path.join(HERE, "fixtures", "move");
const at = (name) => path.join(FIXTURES, name);

const edit = (answer, file) => answer.edits.find((e) => e.file === file);
const text = (answer, file) => answer.files.find((f) => f.file === file)?.text;

function copy(name) {
  const where = mkdtempSync(path.join(os.tmpdir(), "crissp-move-"));
  cpSync(at(name), where, { recursive: true });
  return where;
}

function write(root, answer) {
  for (const { file, text: content } of answer.files) {
    mkdirSync(path.dirname(path.join(root, file)), { recursive: true });
    writeFileSync(path.join(root, file), content);
  }
  for (const file of answer.gone) {
    rmSync(path.join(root, file));
  }
}

function errors(ts, file) {
  return ts.getPreEmitDiagnostics(project(ts, file).program).map((d) => ts.flattenDiagnosticMessageText(d.messageText, "\n"));
}

test("a move rewrites every import of the file: through its alias (kept an alias), its barrel and its own", () => {
  const answer = moved(typescript(), { file: "src/ui/Button.ts", to: "src/ui/forms/Button.ts", check: true }, at("alias"));
  assert.deepEqual(answer.edits.map((e) => e.file).sort(), ["src/app.ts", "src/ui/forms/Button.ts", "src/ui/index.ts"]);
  assert.deepEqual(edit(answer, "src/app.ts").hunks, [
    { line: 1, old: 'import { button } from "@ui/Button";', new: 'import { button } from "@ui/forms/Button";' },
  ]);
  assert.equal(edit(answer, "src/ui/index.ts").hunks[0].new, 'export { button } from "./forms/Button";');
  const own = edit(answer, "src/ui/forms/Button.ts");
  assert.equal(own.from, "src/ui/Button.ts");
  assert.equal(own.hunks[0].new, 'import { total } from "../../money/total";');
  assert.match(text(answer, "src/ui/forms/Button.ts"), /export function button/);
  assert.deepEqual(answer.gone, ["src/ui/Button.ts"]);
  assert.deepEqual(answer.worse, []);
});

test("the moved project, written, type-checks clean", () => {
  const ts = typescript();
  const root = copy("alias");
  write(root, moved(ts, { file: "src/ui/Button.ts", to: "src/ui/forms/Button.ts" }, root));
  assert.deepEqual(errors(ts, path.join(root, "src", "app.ts")), []);
  rmSync(root, { recursive: true });
});

test("without check the type-check is left to the write, and a file with no tsconfig moves among its neighbours", () => {
  const answer = moved(typescript(), { file: "price.jsx", to: "money/price.jsx" }, at("plain"));
  assert.equal(answer.worse, undefined);
  assert.deepEqual(edit(answer, "shop.jsx").hunks, [
    { line: 1, old: 'import { price } from "./price";', new: 'import { price } from "./money/price";' },
  ]);
  assert.deepEqual(edit(answer, "money/price.jsx"), { file: "money/price.jsx", from: "price.jsx", hunks: [] });
});

test("a move that cannot be is refused", () => {
  const ts = typescript();
  assert.throws(() => moved(ts, { file: "src/nothing.ts", to: "src/x.ts" }, at("alias")), (e) => e instanceof Refusal && /is not in the project/.test(e.message));
  assert.throws(() => moved(ts, { file: "src/app.ts", to: "src/ui/index.ts" }, at("alias")), (e) => e instanceof Refusal && /is already there/.test(e.message));
});

test("an extract used in two files: a new file, exported there, imported where it was used, the source file too", () => {
  const answer = extracted(typescript(), { file: "src/money.ts", name: "total", to: "src/total.ts", check: true }, at("users"));
  assert.deepEqual(answer.edits.map((e) => e.file).sort(), ["src/cart.ts", "src/money.ts", "src/report.ts", "src/total.ts"]);
  const made = text(answer, "src/total.ts");
  assert.match(made, /^import \{ Price, VAT \} from "\.\/money";/);
  assert.match(made, /export function total\(prices: Price\[\]\): Price \{\n {2}return/);
  assert.equal(edit(answer, "src/total.ts").created, true);
  assert.match(text(answer, "src/money.ts"), /import \{ total \} from "\.\/total";/);
  assert.match(text(answer, "src/money.ts"), /export const VAT/);
  assert.match(text(answer, "src/cart.ts"), /import \{ total \} from "\.\/total";/);
  assert.match(text(answer, "src/report.ts"), /import \{ format \} from "\.\/money";\nimport \{ total \} from "\.\/total";/);
  assert.deepEqual(answer.gone, []);
  assert.deepEqual(answer.worse, []);
});

test("an extract into a file that is there, and a type by its name", () => {
  const ts = typescript();
  const into = extracted(ts, { file: "src/money.ts", name: "total", to: "src/sums.ts", check: true }, at("users"));
  assert.match(text(into, "src/sums.ts"), /export const count[^]*export function total/);
  assert.equal(edit(into, "src/sums.ts").created, undefined);
  assert.deepEqual(into.worse, []);
  const type = extracted(ts, { file: "src/money.ts", name: "Price", to: "src/price.ts" }, at("users"));
  assert.match(text(type, "src/price.ts"), /export type Price = number;/);
});

test("an extract whose result would not type-check says what it would break", () => {
  const answer = extracted(typescript(), { file: "src/money.ts", name: "total", to: "src/sums.ts", check: true }, at("clash"));
  assert.ok(answer.worse.length > 0);
  assert.match(answer.worse[0], /^src\/sums\.ts:\d+: .*total/);
});

test("an extract that cannot be is refused, naming what there is", () => {
  const ts = typescript();
  const refused = (request, said) => assert.throws(() => extracted(ts, request, at("users")), (e) => e instanceof Refusal && said.test(e.message));
  refused({ file: "src/money.ts", name: "missing", to: "src/x.ts" }, /There is no top-level missing in src\/money\.ts; there are: Price, VAT, total, format/);
  refused({ file: "src/money.ts", name: "total", to: "src/money.ts" }, /into the file it is in/);
  refused({ file: "src/none.ts", name: "total", to: "src/x.ts" }, /is not in the project/);
});

test("text changes apply from the end, so their spans hold", () => {
  const changes = [{ span: { start: 0, length: 1 }, newText: "A" }, { span: { start: 2, length: 1 }, newText: "CC" }];
  assert.equal(applied("abc", changes), "AbCC");
});

function run(script, root, request) {
  const done = spawnSync(process.execPath, [path.join(HERE, "..", script)], { cwd: root, input: JSON.stringify(request), encoding: "utf8" });
  assert.equal(done.status, 0, done.stderr);
  return JSON.parse(done.stdout);
}

test("move.mjs and extract.mjs answer through stdin and stdout, as lib/refactor_move.py runs them", () => {
  assert.deepEqual(run("move.mjs", at("alias"), { file: "src/ui/Button.ts", to: "src/ui/B.ts" }).gone, ["src/ui/Button.ts"]);
  const answer = run("extract.mjs", at("users"), { file: "src/money.ts", name: "format", to: "src/format.ts" });
  assert.ok(answer.files.some((f) => f.file === "src/format.ts"));
  assert.match(run("extract.mjs", at("users"), { file: "src/money.ts", name: "nope", to: "src/x.ts" }).error, /no top-level nope/);
});
