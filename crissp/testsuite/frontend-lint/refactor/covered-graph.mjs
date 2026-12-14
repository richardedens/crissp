// crissp (E11-F10-03): the import graph covered walks, file by file. Every import, re-export, import("…") and require
// of a project's source files, resolved by the compiler's own module resolution (its tsconfig's paths included), turned
// around: who imports this file. A test that imports a barrel counts for every file the barrel re-exports.
//
//   isTest(rel)                     *.test.*, *.spec.*, or a file under __tests__/
//   scan(dir)                       the source files under dir (.ts .tsx .js .jsx .mjs .cjs, no .d.ts), without
//                                   node_modules, builds, coverage and hidden folders
//   resolve(ts, spec, from, opts)   the project file an import names, or null (a package, or not found)
//   importers(ts, files, options)   Map: file → the files that import it
//   reaching(graph, target, test)   the tests that reach target, each with its shortest chain ({test, via}: via from
//                                   the test to the file, both left out), and every file reached; a test is an end
import { readdirSync, readFileSync } from "node:fs";
import path from "node:path";

const SOURCE = /\.(?:[cm]?[jt]s|[jt]sx)$/;
const DECLARATION = /\.d\.[cm]?ts$/;
const SKIP = new Set(["node_modules", "dist", "build", "out", "coverage"]);
const TEST = /\.(?:test|spec)\.[^/]+$|(?:^|\/)__tests__\//;

export const isTest = (rel) => TEST.test(rel.split(path.sep).join("/"));

const folder = (entry) => entry.isDirectory() && !SKIP.has(entry.name) && !entry.name.startsWith(".");
const sourceFile = (entry) => entry.isFile() && SOURCE.test(entry.name) && !DECLARATION.test(entry.name);

export function scan(dir) {
  const found = [];
  for (const entry of readdirSync(dir, { withFileTypes: true })) {
    const at = path.join(dir, entry.name);
    if (folder(entry)) {
      found.push(...scan(at));
    } else if (sourceFile(entry)) {
      found.push(at);
    }
  }
  return found;
}

export function resolve(ts, spec, from, options) {
  const found = ts.resolveModuleName(spec, from, options, ts.sys).resolvedModule;
  return found && !found.isExternalLibraryImport ? path.resolve(found.resolvedFileName) : null;
}

const imported = (ts, file) => ts.preProcessFile(readFileSync(file, "utf8"), true, true).importedFiles;

export function importers(ts, files, options) {
  const graph = new Map();
  for (const file of files) {
    const targets = imported(ts, file).map(({ fileName }) => resolve(ts, fileName, file, options)).filter(Boolean);
    for (const target of targets) {
      graph.set(target, (graph.get(target) ?? new Set()).add(file));
    }
  }
  return graph;
}

// one wave further out: the files that import the wave's, each with its chain; tests are kept, the others walked on
function further(graph, wave, found) {
  const next = [];
  for (const { file, via } of wave) {
    const chain = via === null ? [] : [file, ...via];
    for (const by of [...(graph.get(file) ?? [])].filter((f) => !found.reached.has(f))) {
      found.reached.add(by);
      if (found.isTest(by)) {
        found.tests.push({ test: by, via: chain });
      } else {
        next.push({ file: by, via: chain });
      }
    }
  }
  return next;
}

export function reaching(graph, target, test) {
  const found = { tests: [], reached: new Set([target]), isTest: test };
  let wave = [{ file: target, via: null }];
  while (wave.length) {
    wave = further(graph, wave, found);
  }
  return { tests: found.tests, reached: found.reached };
}
