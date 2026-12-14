// crissp (E11-F10-04): the facts of uses(file, name), over the file's whole project (its tsconfig).
//   facts(ts, file, name, root)  {name, kind, file, uses: [{file, line, via, how, passes}], importers: [{file, line, via}],
//                                props, unpassed, imports, hooks, api}; files from root (the project's folder, the cwd)
import path from "node:path";
import process from "node:process";
import { Refusal, project, unit } from "./ts.mjs";
import { declaredAt, references } from "./uses-find.mjs";
import { api, hooks, imports } from "./uses-own.mjs";
import { declared, passed } from "./uses-passes.mjs";

function place(node, root) {
  const sf = node.getSourceFile();
  const line = sf.getLineAndCharacterOfPosition(node.getStart(sf)).line + 1;
  return { file: path.relative(root, sf.fileName).split(path.sep).join("/"), line };
}

const byPlace = (a, b) => a.file.localeCompare(b.file) || a.line - b.line;

function once(found) {
  const seen = new Set();
  return found.filter((f) => {
    const key = `${f.file}:${f.line} ${f.via}`;
    return !seen.has(key) && seen.add(key);
  });
}

// the unit's function as the program has it (the one units() found, at the same place in the same text)
function inProgram(found, file, root) {
  const sf = found.program.getSourceFile(path.resolve(root, file));
  if (!sf) {
    const config = path.relative(root, found.config);
    throw new Refusal(`${file} is not in the project of ${config}: its include leaves it out`);
  }
  return sf;
}

function fnIn(ts, sf, at) {
  let node = sf;
  while (node.getStart(sf) !== at.getStart() || node.kind !== at.kind) {
    node = node.getChildren(sf).find((c) => c.getStart(sf) <= at.getStart() && at.getStart() < c.getEnd());
  }
  return node;
}

export function facts(ts, file, name, root = process.cwd()) {
  const own = unit(ts, path.resolve(root, file), name);
  const found = project(ts, path.resolve(root, file));
  const sf = inProgram(found, file, root);
  const fn = fnIn(ts, sf, own.node);
  const checker = found.program.getTypeChecker();
  const target = checker.getSymbolAtLocation(declaredAt(ts, sf, fn));
  const { uses, importers } = references(ts, found.program, target);
  const reached = uses.map(({ id, at, via }) => ({ id, via, ...passed(ts, checker, at, fn) }));
  const given = new Set(reached.flatMap((r) => r.given));
  const props = declared(ts, checker, fn, own.kind);
  return {
    name,
    kind: own.kind,
    file,
    uses: once(reached.map(({ id, via, how, passes }) => ({ ...place(id, root), via, how, passes })).sort(byPlace)),
    importers: once(importers.map(({ id, via }) => ({ ...place(id, root), via })).sort(byPlace)),
    props,
    unpassed: props.filter((p) => !given.has(p)),
    imports: imports(ts, sf),
    hooks: hooks(ts, fn),
    api: api(ts, sf, fn),
  };
}
