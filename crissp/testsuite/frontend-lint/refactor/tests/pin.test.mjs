// E11-F10-05: pin proposes a characterization test from how the code is really used, with the kit's real TypeScript
// (run by lint/refactor_tests.py). The fixtures have no node_modules, so the proposal's shape is proven: it parses,
// it imports what it uses, it queries by role, label and text, and it follows the project's runner and folders.
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { cpSync, mkdtempSync, readdirSync, readFileSync, rmSync } from "node:fs";
import os from "node:os";
import path from "node:path";
import process from "node:process";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { propose } from "../pin-propose.mjs";
import { Refusal, typescript } from "../ts.mjs";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const PIN = path.join(HERE, "fixtures", "pin");
const VITE = path.join(PIN, "vite-app");
const JEST = path.join(PIN, "jest-app");
const ts = typescript();

const PAGE = { file: "src/Page.tsx", line: 9, via: "jsx" };
const SAVE_BAR = [
  { ...PAGE, passes: { title: "page.title", label: '"Save"', count: "3", owner: '{ name: "Ada" }', onSave: "save" } },
  { file: "src/Other.tsx", line: 4, via: "jsx", passes: { title: '"Other"' } },
];

function parsed(code, file) {
  const sf = ts.createSourceFile(file, code, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
  assert.deepEqual(sf.parseDiagnostics.map((d) => d.messageText), [], code);
  return sf;
}

// every module the proposal imports, with the names it takes from it
function imports(sf) {
  const found = {};
  for (const st of sf.statements.filter((s) => ts.isImportDeclaration(s))) {
    const clause = st.importClause;
    const names = clause.name ? [clause.name.text] : [];
    const bound = clause.namedBindings?.elements ?? [];
    found[st.moduleSpecifier.text] = [...names, ...bound.map((e) => e.name.text)];
  }
  return found;
}

// the free names the proposal calls (render, screen, vi, …): each is imported, declared, or the runner's global
function used(sf, globals) {
  const declared = new Set([...Object.values(imports(sf)).flat(), ...globals]);
  const free = new Set();
  const visit = (node) => {
    if (ts.isIdentifier(node) && (ts.isVariableDeclaration(node.parent) || ts.isBindingElement(node.parent) || ts.isFunctionDeclaration(node.parent))) {
      declared.add(node.text);
    }
    if (ts.isCallExpression(node) || ts.isPropertyAccessExpression(node)) {
      const head = node.expression;
      if (ts.isIdentifier(head)) {
        free.add(head.text);
      }
    }
    ts.forEachChild(node, visit);
  };
  visit(sf);
  return [...free].filter((name) => !declared.has(name));
}

function neverByInternals(code) {
  assert.doesNotMatch(code, /TestId|querySelector|className|container\./);
}

// covers: E11-F10-05/AC-1, AC-3, AC-4 (a real caller's props, role, label and text; vitest; what it could not infer)
test("a component: rendered as its real caller renders it, queried by role, label and text, its handler a mock", () => {
  const { path: at, code, check } = propose(ts, { file: "src/SaveBar.tsx", name: "SaveBar", uses: SAVE_BAR }, VITE);
  assert.equal(at, "src/SaveBar.test.tsx");
  const sf = parsed(code, at);
  const from = imports(sf);
  assert.deepEqual(from.vitest.sort(), ["describe", "expect", "it", "vi"]);
  assert.deepEqual(from["@testing-library/react"].sort(), ["render", "screen"]);
  assert.deepEqual(from["@testing-library/user-event"], ["userEvent"]);
  assert.deepEqual(from["react-router-dom"], ["MemoryRouter"]);
  assert.deepEqual(from["./ThemeContext"], ["ThemeContext"]);
  assert.deepEqual(from["./SaveBar"], ["SaveBar"]);
  assert.deepEqual(used(sf, []), []);
  assert.match(code, /label="Save"/);
  assert.match(code, /count=\{3\}/);
  assert.match(code, /owner=\{\{ name: "Ada" \}\}/);
  assert.match(code, /const title = undefined as never; \/\/ placeholder: src\/Page\.tsx:9 passes page\.title/);
  assert.match(code, /const onSave = vi\.fn\(\)/);
  assert.doesNotMatch(code, /onCancel/); // optional, and the caller does not pass it
  assert.match(code, /screen\.getByLabelText\("Note"\)\)\.toBeInTheDocument\(\)/);
  assert.match(code, /await userEvent\.click\(screen\.getByRole\("button", \{ name: "Save" \}\)\);\s+expect\(onSave\)\.toHaveBeenCalled\(\)/);
  assert.match(code, /<MemoryRouter>/);
  assert.match(code, /<ThemeContext\.Provider value=\{theme\}>/);
  neverByInternals(code);
  const said = check.join("\n");
  assert.match(said, /src\/Page\.tsx:9/);
  assert.match(said, /fill in title/);
  assert.match(said, /ThemeContext/);
  assert.match(said, /useNavigate/);
  assert.match(said, /not asserted/); // <h2>{title}</h2> shows a placeholder
});

// covers: E11-F10-05/AC-1, AC-3, AC-4 (jest: its globals, folder, naming and setup; the providers named)
test("a JavaScript component under jest: its globals, its folder and naming, its setup and the providers it needs", () => {
  const uses = [{ file: "src/App.jsx", line: 3, via: "jsx", passes: { name: '"Ada"', onClose: "() => setOpen(false)" } }];
  const { path: at, code, check } = propose(ts, { file: "src/Greeting.jsx", name: "Greeting", uses }, JEST);
  assert.equal(at, "src/__tests__/Greeting.spec.jsx");
  const sf = parsed(code, at);
  const from = imports(sf);
  assert.equal(from.vitest, undefined);
  assert.deepEqual(from["../Greeting"], ["Greeting"]);
  assert.match(code, /^import Greeting from "\.\.\/Greeting";$/m);
  assert.deepEqual(from["@tanstack/react-query"].sort(), ["QueryClient", "QueryClientProvider"]);
  assert.deepEqual(used(sf, ["describe", "it", "expect", "jest"]), []);
  assert.match(code, /const onClose = jest\.fn\(\)/);
  assert.match(code, /fireEvent\.click\(screen\.getByRole\("button", \{ name: "Close" \}\)\)/);
  assert.match(code, /getByRole\("heading", \{ name: "Hello Ada" \}\)\)\.toBeTruthy\(\)/);
  assert.match(code, /getByLabelText\("Reply"\)/);
  assert.doesNotMatch(code, /as never|mood/);
  neverByInternals(code);
  const said = check.join("\n");
  assert.match(said, /test\/setup\.js/);
  assert.match(said, /useAuth/);
  assert.match(said, /QueryClientProvider/);
});

// covers: E11-F10-05/AC-2, AC-4 (a hook called with each real caller's arguments)
test("a hook: renderHook with each real caller's arguments, its result as a snapshot", () => {
  const uses = [
    { file: "src/A.tsx", line: 2, via: "call", passes: { start: "5" } },
    { file: "src/B.tsx", line: 7, via: "call", passes: { start: "initial", step: "2" } },
  ];
  const { path: at, code, check } = propose(ts, { file: "src/useCounter.ts", name: "useCounter", uses }, VITE);
  assert.equal(at, "src/useCounter.test.tsx");
  const sf = parsed(code, at);
  assert.deepEqual(imports(sf)["@testing-library/react"], ["renderHook"]);
  assert.deepEqual(used(sf, []), []);
  assert.match(code, /renderHook\(\(\) => useCounter\(5\)\)/);
  assert.match(code, /renderHook\(\(\) => useCounter\(start, 2\)\)/);
  assert.match(code, /expect\(result\.current\)\.toMatchSnapshot\(\)/);
  assert.doesNotMatch(code, /wrapper/);
  assert.match(check.join("\n"), /fill in start \(src\/B\.tsx:7 passes initial\)/);
});

// covers: E11-F10-05/AC-4 (no callers: each parameter a named placeholder, said)
test("a function without the uses tool: called with its declared parameters, each a named placeholder", () => {
  const { path: at, code, check } = propose(ts, { file: "src/total.ts", name: "total", uses: null }, VITE);
  assert.equal(at, "src/total.test.ts");
  const sf = parsed(code, at);
  assert.deepEqual(used(sf, []), []);
  assert.match(code, /expect\(total\(prices, discount\)\)\.toMatchSnapshot\(\)/);
  const said = check.join("\n");
  assert.match(said, /without the uses tool/);
  assert.match(said, /fill in prices/);
  assert.match(said, /src\/total\.test\.ts is there: add these cases to it/);
});

// covers: E11-F10-05/AC-2, AC-4 (a real caller's arguments, awaited; no caller found is said)
test("an async function awaits its result; a default export is imported as one", () => {
  const uses = [{ file: "src/a.ts", line: 1, via: "call", passes: { id: '"a1"' } }];
  const asynchronous = propose(ts, { file: "src/total.ts", name: "fetchTotal", uses }, VITE);
  assert.match(asynchronous.code, /await expect\(fetchTotal\("a1"\)\)\.resolves\.toMatchSnapshot\(\)/);
  assert.match(asynchronous.code, /it\("[^"]+", async \(\) =>/);
  const hidden = propose(ts, { file: "src/total.ts", name: "hidden", uses: [] }, VITE);
  assert.match(hidden.code, /^import hidden from "\.\/total";$/m);
  assert.match(hidden.code, /expect\(hidden\(\)\)\.toMatchSnapshot\(\)/);
  assert.match(hidden.check.join("\n"), /no caller found/);
});

// covers: E11-F10-05/AC-3, AC-4 (no runner in package.json: vitest, and said)
test("a project with no runner in its package.json: vitest, said", () => {
  const { path: at, code, check } = propose(ts, { file: "lib/slug.mjs", name: "slug", uses: [] }, path.join(PIN, "bare"));
  assert.equal(at, "lib/slug.test.mjs");
  parsed(code, at);
  assert.match(code, /from "vitest"/);
  assert.match(check.join("\n"), /no vitest or jest in package\.json/);
});

test("the project's folder may be given from the current one", () => {
  const request = { file: "src/Greeting.jsx", name: "Greeting", uses: [] };
  assert.deepEqual(propose(ts, request, path.relative(process.cwd(), JEST)), propose(ts, request, JEST));
});

test("a name the file does not have is refused, naming the ones it has", () => {
  assert.throws(
    () => propose(ts, { file: "src/total.ts", name: "missing", uses: [] }, VITE),
    (err) => err instanceof Refusal && /there are: total, fetchTotal, hidden/.test(err.message),
  );
});

// covers: E11-F10-05/AC-3 (as the crissp tool runs it: the test's path)
test("pin.mjs answers through stdin and stdout, as lib/refactor_node.py runs it", () => {
  const done = spawnSync(process.execPath, [path.join(HERE, "..", "pin.mjs")], {
    cwd: VITE,
    input: JSON.stringify({ file: "src/total.ts", name: "total", uses: [] }),
    encoding: "utf8",
  });
  assert.equal(done.status, 0, done.stderr);
  const answer = JSON.parse(done.stdout);
  assert.equal(answer.path, "src/total.test.ts");
  assert.match(answer.code, /toMatchSnapshot/);
});

// covers: E11-F10-05/AC-2 (a plain function called with its real callers' arguments, each caller its own case)
test("a function: called with each real caller's arguments, by parameter", () => {
  const uses = [
    { file: "src/Cart.tsx", line: 3, via: "call", passes: { prices: "[1, 2]", discount: "0.5" } },
    { file: "src/Till.tsx", line: 8, via: "call", passes: { prices: "[]", discount: "0" } },
  ];
  const { code, check } = propose(ts, { file: "src/total.ts", name: "total", uses }, VITE);
  assert.deepEqual(used(parsed(code, "src/total.test.ts"), []), []);
  assert.match(code, /expect\(total\(\[1, 2\], 0\.5\)\)\.toMatchSnapshot\(\)/);
  assert.match(code, /expect\(total\(\[\], 0\)\)\.toMatchSnapshot\(\)/);
  assert.doesNotMatch(code, /as never/);
  assert.match(check.join("\n"), /src\/Cart\.tsx:3/);
});

// covers: E11-F10-05/AC-3 (vitest's setup file, from vitest.config.ts, is named)
test("a vitest project's setup file is named from its config", () => {
  const { check } = propose(ts, { file: "src/total.ts", name: "total", uses: [] }, VITE);
  assert.ok(check.includes("setup: src/setupTests.ts (vitest loads it)"), check.join("\n"));
});

// covers: E11-F10-05/AC-1, AC-4 (a component with only a test id and a class: never queried by them, and said)
test("a component with nothing to find by role, label or text is never queried by its test id or class", () => {
  const uses = [{ file: "src/Board.tsx", line: 5, via: "jsx", passes: { onPick: "pick" } }];
  const { code, check } = propose(ts, { file: "src/Tile.tsx", name: "Tile", uses }, VITE);
  parsed(code, "src/Tile.test.tsx");
  neverByInternals(code);
  assert.doesNotMatch(code, /"tile"/);
  assert.match(code, /const onPick = vi\.fn\(\)/);
  assert.match(check.join("\n"), /nothing found by role, label or text/);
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

// covers: E11-F10-05/AC-5 (the real pin.mjs, in a copy of the project: not one file added or changed)
test("pin writes nothing: the project's files are the same after a proposal", () => {
  const copy = mkdtempSync(path.join(os.tmpdir(), "crissp-pin-"));
  try {
    cpSync(VITE, copy, { recursive: true });
    const before = contents(copy);
    const done = spawnSync(process.execPath, [path.join(HERE, "..", "pin.mjs")], {
      cwd: copy,
      input: JSON.stringify({ file: "src/SaveBar.tsx", name: "SaveBar", uses: SAVE_BAR }),
      encoding: "utf8",
    });
    assert.equal(done.status, 0, done.stderr);
    assert.equal(JSON.parse(done.stdout).path, "src/SaveBar.test.tsx");
    assert.deepEqual(contents(copy), before);
  } finally {
    rmSync(copy, { recursive: true, force: true });
  }
});
