// E11-F10-07: move a file and extract a function, component, hook or type, through TypeScript's language service, with
// the kit's real TypeScript (run by lint/refactor_tests.py). The scripts only answer edits and texts; what writes them
// is lib/refactor_move.py. A test that writes copies its fixture to a temporary folder first.
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { cpSync, existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import os from "node:os";
import path from "node:path";
import process from "node:process";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { Refusal, project, typescript } from "../ts.mjs";
import { applied, moved } from "../move-edits.mjs";
import { extracted } from "../extract-edits.mjs";
import { call, project as repository } from "./tool.mjs";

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

// covers: E11-F10-07/AC-1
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

// covers: E11-F10-07/AC-1
test("the moved project, written, type-checks clean", () => {
  const ts = typescript();
  const root = copy("alias");
  write(root, moved(ts, { file: "src/ui/Button.ts", to: "src/ui/forms/Button.ts" }, root));
  assert.deepEqual(errors(ts, path.join(root, "src", "app.ts")), []);
  rmSync(root, { recursive: true });
});

// covers: E11-F10-07/AC-1
test("without check the type-check is left to the write, and a file with no tsconfig moves among its neighbours", () => {
  const answer = moved(typescript(), { file: "price.jsx", to: "money/price.jsx" }, at("plain"));
  assert.equal(answer.worse, undefined);
  assert.deepEqual(edit(answer, "shop.jsx").hunks, [
    { line: 1, old: 'import { price } from "./price";', new: 'import { price } from "./money/price";' },
  ]);
  assert.deepEqual(edit(answer, "money/price.jsx"), { file: "money/price.jsx", from: "price.jsx", hunks: [] });
});

// covers: E11-F10-07/AC-1 (a move that cannot be)
test("a move that cannot be is refused", () => {
  const ts = typescript();
  assert.throws(() => moved(ts, { file: "src/nothing.ts", to: "src/x.ts" }, at("alias")), (e) => e instanceof Refusal && /is not in the project/.test(e.message));
  assert.throws(() => moved(ts, { file: "src/app.ts", to: "src/ui/index.ts" }, at("alias")), (e) => e instanceof Refusal && /is already there/.test(e.message));
});

// covers: E11-F10-07/AC-2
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

// covers: E11-F10-07/AC-2
test("an extract into a file that is there, and a type by its name", () => {
  const ts = typescript();
  const into = extracted(ts, { file: "src/money.ts", name: "total", to: "src/sums.ts", check: true }, at("users"));
  assert.match(text(into, "src/sums.ts"), /export const count[^]*export function total/);
  assert.equal(edit(into, "src/sums.ts").created, undefined);
  assert.deepEqual(into.worse, []);
  const type = extracted(ts, { file: "src/money.ts", name: "Price", to: "src/price.ts" }, at("users"));
  assert.match(text(type, "src/price.ts"), /export type Price = number;/);
});

// covers: E11-F10-07/AC-4 (what the write is refused on)
test("an extract whose result would not type-check says what it would break", () => {
  const answer = extracted(typescript(), { file: "src/money.ts", name: "total", to: "src/sums.ts", check: true }, at("clash"));
  assert.ok(answer.worse.length > 0);
  assert.match(answer.worse[0], /^src\/sums\.ts:\d+: .*total/);
});

// covers: E11-F10-07/AC-2 (an extract that cannot be)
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

// covers: E11-F10-07/AC-1, AC-2 (the scripts as lib/refactor_move.py runs them)
test("move.mjs and extract.mjs answer through stdin and stdout, as lib/refactor_move.py runs them", () => {
  assert.deepEqual(run("move.mjs", at("alias"), { file: "src/ui/Button.ts", to: "src/ui/B.ts" }).gone, ["src/ui/Button.ts"]);
  const answer = run("extract.mjs", at("users"), { file: "src/money.ts", name: "format", to: "src/format.ts" });
  assert.ok(answer.files.some((f) => f.file === "src/format.ts"));
  assert.match(run("extract.mjs", at("users"), { file: "src/money.ts", name: "nope", to: "src/x.ts" }).error, /no top-level nope/);
});

// E11-F10-07, reviewed against the acceptance criteria (F-216): move and extract end to end, through the crissp tool's
// registry with the real TypeScript, written by lib/refactor_move.py into a copy of the fixture.
function files(root) {
  const found = {};
  const walk = (folder) => {
    for (const entry of readdirSync(folder, { withFileTypes: true })) {
      const where = path.join(folder, entry.name);
      if (entry.name === ".git") {
        continue;
      }
      if (entry.isDirectory()) {
        walk(where);
      } else {
        found[path.relative(root, where)] = readFileSync(where, "utf8");
      }
    }
  };
  walk(root);
  return found;
}

const read = (root, file) => readFileSync(path.join(root, file), "utf8");

test("AC-1: a move rewrites every import, through both aliases, a type-only import, a star re-export and a dynamic import", () => {
  const ts = typescript();
  const root = repository(at("reexport"));
  const { text: said, refused } = call(root, "move", { file: "src/ui/Button.ts", to: "src/ui/forms/Button.ts", write: true });
  assert.equal(refused, false, said);
  assert.match(said, /Written: /);
  assert.equal(existsSync(path.join(root, "src", "ui", "Button.ts")), false);
  assert.match(read(root, "src/ui/forms/Button.ts"), /export function button/);
  const app = read(root, "src/app.ts");
  assert.match(app, /import type \{ Label \} from "@ui\/forms\/Button";/);
  // an alias stays an alias; the language service may take the other one of the two that reach the file
  assert.match(app, /import \{ button \} from "@\/?ui\/forms\/Button";/);
  assert.match(read(root, "src/ui/index.ts"), /export \* from "\.\/forms\/Button";/);
  assert.match(read(root, "src/lazy.ts"), /await import\("\.\/ui\/forms\/Button"\)/);
  assert.deepEqual(errors(ts, path.join(root, "src", "app.ts")), []);
});

test("AC-1: the alias and barrel move written by the tool type-checks clean", () => {
  const ts = typescript();
  const root = repository(at("alias"));
  const { text: said } = call(root, "move", { file: "src/ui/Button.ts", to: "src/ui/forms/Button.ts", write: true });
  assert.match(said, /Written: 3 files/);
  assert.match(read(root, "src/app.ts"), /from "@ui\/forms\/Button"/);
  assert.match(read(root, "src/ui/index.ts"), /from "\.\/forms\/Button"/);
  assert.match(read(root, "src/ui/forms/Button.ts"), /from "\.\.\/\.\.\/money\/total"/);
  assert.deepEqual(errors(ts, path.join(root, "src", "app.ts")), []);
});

test("AC-2: extract moves the code, exports it, and imports it in each file that used it, the source file too", () => {
  const ts = typescript();
  const root = repository(at("users"));
  const { text: said, refused } = call(root, "extract", { file: "src/money.ts", name: "total", to: "src/total.ts", write: true });
  assert.equal(refused, false, said);
  assert.match(read(root, "src/total.ts"), /export function total\(/);
  assert.doesNotMatch(read(root, "src/money.ts"), /function total\(/);
  for (const user of ["src/money.ts", "src/cart.ts", "src/report.ts"]) {
    assert.match(read(root, user), /import \{ total \} from "\.\/total";/, user);
  }
  assert.deepEqual(errors(ts, path.join(root, "src", "report.ts")), []);
  assert.deepEqual(errors(ts, path.join(root, "src", "cart.ts")), []);
});

test("AC-3: without write, move and extract change nothing and list the edits", () => {
  const root = repository(at("alias"));
  const before = files(root);
  const move = call(root, "move", { file: "src/ui/Button.ts", to: "src/ui/forms/Button.ts" }).text;
  assert.match(move, /^move src\/ui\/Button\.ts → src\/ui\/forms\/Button\.ts: 3 files change/);
  assert.match(move, /^src\/app\.ts$/m);
  assert.match(move, /@ui\/Button.* → .*@ui\/forms\/Button/);
  assert.match(move, /^src\/ui\/index\.ts$/m);
  const users = repository(at("users"));
  const unwritten = files(users);
  const extract = call(users, "extract", { file: "src/money.ts", name: "total", to: "src/total.ts" }).text;
  assert.match(extract, /^extract total from src\/money\.ts → src\/total\.ts: 4 files change/);
  assert.match(extract, /^src\/total\.ts \(new\)$/m);
  assert.deepEqual(files(root), before);
  assert.deepEqual(files(users), unwritten);
});

test("AC-4: with write, a result that does not type-check writes nothing and says why", () => {
  const root = repository(at("clash"));
  const before = files(root);
  const { text: said } = call(root, "extract", { file: "src/money.ts", name: "total", to: "src/sums.ts", write: true });
  assert.match(said, /Nothing written: the result type-checks worse than before:/);
  assert.match(said, /src\/sums\.ts:\d+: .*total/);
  assert.deepEqual(files(root), before);
});

test("AC-4: with write, a move into crissp's files or out of the project writes nothing and says why", () => {
  const root = repository(at("alias"));
  const before = files(root);
  for (const to of ["crissp/Button.ts", ".githooks/Button.ts", "../Button.ts"]) {
    const { text: said, refused } = call(root, "move", { file: "src/ui/Button.ts", to, write: true });
    assert.ok(refused || /Nothing written: /.test(said), `${to}: ${said}`);
    assert.match(said, /crissp's|outside the project/, to);
  }
  assert.deepEqual(files(root), before);
  assert.equal(existsSync(path.join(root, "..", "Button.ts")), false);
});
