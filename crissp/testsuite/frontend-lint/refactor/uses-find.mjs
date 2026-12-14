// crissp (E11-F10-04): where a symbol is used across a program, by the type checker, so aliases, re-exports, renamed,
// default, namespace and lazy imports are all followed.
//   declaredAt(ts, sf, fn)            the identifier that names a unit's function in the program's source file
//   references(ts, program, target)   {uses: [{id, at, via}], importers: [{id, via}]}: every identifier that is the
//                                     target (at: the node that is used, the identifier or ns.Name), and every import,
//                                     re-export and lazy import() that brings it in
import { describeImport } from "./uses-via.mjs";

// the identifier that names a function: its own name, or the variable it is assigned to (through memo(…) and the like)
function nameNode(ts, fn) {
  if (fn.name && !ts.isFunctionExpression(fn)) {
    return fn.name;
  }
  let at = fn.parent;
  while (!ts.isVariableDeclaration(at)) {
    at = at.parent;
  }
  return at.name;
}

function nodeAt(node, pos) {
  const child = node.getChildren().find((c) => c.getStart() <= pos && pos < c.getEnd());
  return child ? nodeAt(child, pos) : node;
}

export function declaredAt(ts, sf, fn) {
  return nodeAt(sf, nameNode(ts, fn).getStart());
}

function resolved(checker, ts, symbol) {
  return symbol && symbol.flags & ts.SymbolFlags.Alias ? checker.getAliasedSymbol(symbol) : symbol;
}

function walk(ts, node, visit) {
  visit(node);
  ts.forEachChild(node, (child) => walk(ts, child, visit));
}

export function scanned(program) {
  return program.getSourceFiles().filter((sf) => !sf.isDeclarationFile && !sf.fileName.includes("/node_modules/"));
}

function isImportCall(ts, node) {
  return ts.isCallExpression(node) && node.expression.kind === ts.SyntaxKind.ImportKeyword && node.arguments.length > 0;
}

function enclosingVariable(ts, node) {
  let at = node.parent;
  while (at && !ts.isVariableDeclaration(at) && !ts.isSourceFile(at)) {
    at = at.parent;
  }
  return at && ts.isVariableDeclaration(at) && ts.isIdentifier(at.name) ? at.name : null;
}

// the variables that hold the target through lazy(() => import("./X")) (its module's default export): symbol → via
function lazies(ts, checker, files, target) {
  const found = new Map();
  const visit = (node) => {
    if (!isImportCall(ts, node)) {
      return;
    }
    const module = checker.getSymbolAtLocation(node.arguments[0]);
    const fallback = module && checker.getExportsOfModule(module).find((s) => s.escapedName === "default");
    const name = enclosingVariable(ts, node);
    if (name && resolved(checker, ts, fallback) === target) {
      found.set(checker.getSymbolAtLocation(name), { via: `lazy import(${node.arguments[0].getText()}) as ${name.text}`, id: node });
    }
  };
  files.forEach((sf) => walk(ts, sf, visit));
  return found;
}

const IMPORTING = ["ImportSpecifier", "ImportClause", "NamespaceImport", "ImportEqualsDeclaration", "ExportSpecifier", "ExportAssignment"];

function importing(ts, id) {
  return IMPORTING.some((kind) => id.parent.kind === ts.SyntaxKind[kind]);
}

function declaring(ts, id) {
  const parent = id.parent;
  const declares = ts.isVariableDeclaration(parent) || ts.isFunctionDeclaration(parent) || ts.isFunctionExpression(parent);
  return (declares && parent.name === id) || (ts.isJsxClosingElement(parent) && parent.tagName === id);
}

// the node that is used: the identifier, or ns.Name when it is reached through a namespace; and the node whose symbol
// says which import it came through
function usedNode(ts, id) {
  const parent = id.parent;
  if (ts.isPropertyAccessExpression(parent) && parent.name === id) {
    return { at: parent, through: parent.expression };
  }
  return { at: id, through: id };
}

// one use: what is used, and which import (or lazy import) it came through
function useOf(ts, checker, id, lazy) {
  const { at, through } = usedNode(ts, id);
  const imported = checker.getSymbolAtLocation(through)?.declarations?.[0];
  return { id, at, through: imported ?? through, via: lazy?.via ?? describeImport(ts, imported) };
}

export function references(ts, program, target) {
  const checker = program.getTypeChecker();
  const files = scanned(program);
  const lazy = lazies(ts, checker, files, target);
  const uses = [];
  const importers = [...lazy.values()];
  const visit = (id) => {
    if (!ts.isIdentifier(id) || declaring(ts, id)) {
      return;
    }
    const symbol = checker.getSymbolAtLocation(id);
    const held = resolved(checker, ts, symbol);
    if (held !== target && !lazy.has(held)) {
      return;
    }
    if (importing(ts, id)) {
      importers.push({ id, via: describeImport(ts, id.parent) });
      return;
    }
    const use = useOf(ts, checker, id, lazy.get(held));
    uses.push(use);
    if (use.at !== id) {
      importers.push({ id: use.through, via: use.via }); // the namespace import it came through
    }
  };
  files.forEach((sf) => walk(ts, sf, visit));
  return { uses, importers };
}
