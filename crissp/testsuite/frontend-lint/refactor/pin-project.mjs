// crissp (E11-F10-05): how a project tests, for pin: its runner and Testing Library from the nearest package.json,
// its setup file, and where and how its existing tests are named.
//
//   testing(file, root)              {dir, runner, guessed, setup, jestDom, userEvent, router}: dir is the package's
//                                    folder; guessed when the package.json names neither vitest nor jest
//   testPath(file, kind, project)    where the test of a unit of this kind in this file goes, as its tests are placed
import { existsSync, readdirSync, readFileSync } from "node:fs";
import path from "node:path";

const RUNNERS = ["vitest", "jest"];
const ROUTERS = ["react-router-dom", "react-router"];
const CONFIGS = {
  vitest: ["vitest.config.ts", "vitest.config.mts", "vitest.config.js", "vitest.config.mjs", "vite.config.ts", "vite.config.js"],
  jest: ["jest.config.ts", "jest.config.js", "jest.config.mjs", "jest.config.cjs"],
};
const SETUP = { vitest: /setupFiles\s*:\s*\[?\s*["']([^"']+)/, jest: /setupFilesAfterEnv\s*:\s*\[?\s*["']([^"']+)/ };
const TEST = /\.(test|spec)\.[cm]?[jt]sx?$/;
const SKIP = new Set(["node_modules", "dist", "build", "coverage"]);
const FOLDERS = new Set(["test", "tests"]);
const TS = new Set([".ts", ".tsx", ".mts", ".cts"]);

function nearestPackage(file, root) {
  for (let dir = path.dirname(file); dir.startsWith(root); dir = path.dirname(dir)) {
    const at = path.join(dir, "package.json");
    if (existsSync(at)) {
      return { dir, json: JSON.parse(readFileSync(at, "utf8")) };
    }
  }
  return { dir: root, json: {} };
}

function runnerOf(json, deps) {
  const script = json.scripts?.test ?? "";
  return RUNNERS.find((r) => deps.has(r) || script.includes(r));
}

// the setup file the runner loads first: from its config file, or from package.json's "jest"
function setupOf(dir, runner, json) {
  const inPackage = json.jest?.setupFilesAfterEnv?.[0];
  if (runner === "jest" && inPackage) {
    return inPackage.replace("<rootDir>/", "");
  }
  for (const name of CONFIGS[runner]) {
    const at = path.join(dir, name);
    const hit = existsSync(at) && SETUP[runner].exec(readFileSync(at, "utf8"));
    if (hit) {
      return path.normalize(hit[1].replace("<rootDir>/", ""));
    }
  }
  return null;
}

function loadsJestDom(dir, setup) {
  const at = setup && path.join(dir, setup);
  return Boolean(at && existsSync(at) && readFileSync(at, "utf8").includes("@testing-library/jest-dom"));
}

export function testing(file, root) {
  const { dir, json } = nearestPackage(file, root);
  const deps = new Set(Object.keys({ ...json.dependencies, ...json.devDependencies }));
  const found = runnerOf(json, deps);
  const runner = found ?? "vitest";
  const setup = setupOf(dir, runner, json);
  return {
    dir,
    runner,
    guessed: !found,
    setup,
    jestDom: loadsJestDom(dir, setup),
    userEvent: deps.has("@testing-library/user-event"),
    router: ROUTERS.find((r) => deps.has(r)) ?? ROUTERS[0],
  };
}

// the project's first test file, in file order: how its tests are named and placed
function firstTest(dir) {
  const entries = readdirSync(dir, { withFileTypes: true }).sort((a, b) => a.name.localeCompare(b.name));
  for (const entry of entries) {
    const at = path.join(dir, entry.name);
    if (entry.isFile() && TEST.test(entry.name)) {
      return at;
    }
    const deeper = entry.isDirectory() && !SKIP.has(entry.name) && !entry.name.startsWith(".") && firstTest(at);
    if (deeper) {
      return deeper;
    }
  }
  return null;
}

function extension(file, kind) {
  const ext = path.extname(file);
  if (kind === "function") {
    return ext;
  }
  return TS.has(ext) ? ".tsx" : ".jsx";
}

// the folder a test goes in: beside the file, in a __tests__ beside it, or mirrored under a test folder
function folder(file, dir, example) {
  if (!example) {
    return path.dirname(file);
  }
  if (path.basename(path.dirname(example)) === "__tests__") {
    return path.join(path.dirname(file), "__tests__");
  }
  const top = path.relative(dir, example).split(path.sep)[0];
  if (!FOLDERS.has(top)) {
    return path.dirname(file);
  }
  const inside = path.relative(dir, path.dirname(file)).split(path.sep);
  return path.join(dir, top, ...(inside[0] === "src" ? inside.slice(1) : inside));
}

export function testPath(file, kind, project) {
  const example = firstTest(project.dir);
  const suffix = example ? TEST.exec(example)[1] : "test";
  const base = path.basename(file, path.extname(file));
  return path.join(folder(file, project.dir, example), `${base}.${suffix}${extension(file, kind)}`);
}
