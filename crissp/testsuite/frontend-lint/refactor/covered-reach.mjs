// crissp (E11-F10-03): what reaches a file of a project: the tests that import it (through barrels, re-exports and the
// tsconfig's paths), the routes that render it and the screens it is. The files read are the tsconfig's and every source
// file under the file's package (its nearest package.json), so tests the tsconfig leaves out are found too.
//   request: {"file": "<path from the project's folder>", "function": "<name>"?}
//   answer:  {file, unit: {name, start, end} | null, tests: [{test, via}], routes: [{route, from}], screens, scanned}
//            paths from the project's folder; via: the files between the test and the file, from the test's side
import { existsSync } from "node:fs";
import path from "node:path";
import process from "node:process";
import { importers, isTest, reaching, scan } from "./covered-graph.mjs";
import { routesTo, screens } from "./covered-routes.mjs";
import { Refusal, project, unit, units } from "./ts.mjs";

const posix = (rel) => rel.split(path.sep).join("/");

function chosen(ts, target, name) {
  if (!name) {
    return null;
  }
  const { start, end } = unit(ts, target, name);
  return { name, start, end };
}

// the files read: the tsconfig's and every source file under the package, once each
function readFiles(ts, target) {
  const own = project(ts, target);
  const manifest = ts.findConfigFile(path.dirname(target), ts.sys.fileExists, "package.json");
  const base = manifest ? path.dirname(manifest) : own.root;
  const files = [...new Set([...own.files, ...scan(base)].map((file) => path.resolve(file)))];
  return { base, files, options: own.options };
}

export function reach(ts, request, root = process.cwd()) {
  const target = path.resolve(root, request.file);
  if (!existsSync(target)) {
    throw new Refusal(`No file ${request.file}`);
  }
  const picked = chosen(ts, target, request.function);
  const all = units(ts, target);
  const read = readFiles(ts, target);
  const found = reaching(importers(ts, read.files, read.options), target, (file) => isTest(path.relative(read.base, file)));
  const ask = { ...read, target, reached: found.reached, names: new Set(all.map((u) => u.name)), root: read.base };
  const rel = (file) => posix(path.relative(root, file));
  return {
    file: rel(target),
    unit: picked,
    tests: found.tests.map(({ test, via }) => ({ test: rel(test), via: via.map(rel) })),
    routes: routesTo(ts, ask).map((hit) => ({ route: hit.path, from: rel(hit.file) })),
    screens: screens(target, all.filter((u) => u.kind === "component").map((u) => u.name)),
    scanned: read.files.length,
  };
}
