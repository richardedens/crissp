// crissp (E11-F10-05): what pin reads of the unit it pins: how it is exported, what it takes (a component's props, a
// function's or hook's parameters), whether it is async, and the hooks it calls.
//
//   shape(ts, file, name)   {name, kind, node, exported, params, async, hooks, imports}
//                           params: [{name, optional, handler}] (a default value makes one optional);
//                           exported: "default", "named" or null; hooks: [{hook, arg}] (arg: the first argument's text);
//                           imports: {local name: module specifier} of the file
import { project, unit } from "./ts.mjs";

const HANDLER = /^on[A-Z]/;

// exported where it is declared: export function …, export default function …, export const …
function exportedThere(ts, name, declaration) {
  const own = declaration.name?.getText() === name;
  const flags = own ? ts.getCombinedModifierFlags(declaration) : 0;
  if (flags & ts.ModifierFlags.Default) {
    return "default";
  }
  return flags & ts.ModifierFlags.Export ? "named" : null;
}

// exported further on: export default Name, export { Name }
function exportedLater(ts, sf, name) {
  for (const st of sf.statements) {
    if (ts.isExportAssignment(st) && st.expression.getText() === name) {
      return "default";
    }
    const named = ts.isExportDeclaration(st) && st.exportClause && ts.isNamedExports(st.exportClause);
    if (named && st.exportClause.elements.some((e) => (e.propertyName ?? e.name).text === name)) {
      return "named";
    }
  }
  return null;
}

function exportKind(ts, sf, name, declaration) {
  return exportedThere(ts, name, declaration) ?? exportedLater(ts, sf, name);
}

// the declaration that carries a unit's export modifiers: the function itself, or its variable statement
function declarationOf(ts, node) {
  let at = node;
  while (at.parent && !ts.isSourceFile(at.parent) && !ts.isFunctionDeclaration(at)) {
    at = at.parent;
  }
  return ts.isVariableStatement(at) ? at.declarationList.declarations[0] : at;
}

// the same node in the program's own source file, which the type checker knows
function inProgram(ts, program, file, node) {
  const sf = program.getSourceFile(file);
  let found = null;
  const visit = (at) => {
    if (at.pos === node.pos && at.end === node.end && at.kind === node.kind) {
      found = at;
    }
    if (!found && at.pos <= node.pos && at.end >= node.end) {
      ts.forEachChild(at, visit);
    }
  };
  if (sf) {
    visit(sf);
  }
  return found;
}

function bindingNames(ts, param) {
  if (!ts.isObjectBindingPattern(param.name)) {
    return [];
  }
  return param.name.elements.map((e) => ({
    name: (e.propertyName ?? e.name).getText(),
    optional: Boolean(e.initializer),
  }));
}

function typedProps(ts, checker, param) {
  if (!checker || !param.type) {
    return [];
  }
  return checker.getTypeAtLocation(param).getProperties().map((symbol) => {
    const type = checker.getTypeOfSymbolAtLocation(symbol, param).getNonNullableType();
    const optional = Boolean(symbol.flags & ts.SymbolFlags.Optional);
    return { name: symbol.name, optional, callable: type.getCallSignatures().length > 0 };
  });
}

// a component's props: from its type where it has one, else from its destructuring
function props(ts, checker, param) {
  if (!param) {
    return [];
  }
  const pattern = new Map(bindingNames(ts, param).map((p) => [p.name, p]));
  const typed = typedProps(ts, checker, param);
  const all = typed.length ? typed : [...pattern.values()];
  return all.map((p) => ({
    name: p.name,
    optional: p.optional || Boolean(pattern.get(p.name)?.optional),
    handler: HANDLER.test(p.name) || Boolean(p.callable),
  }));
}

function parameters(ts, fn) {
  return fn.parameters.map((p, i) => ({
    name: ts.isIdentifier(p.name) ? p.name.text : `arg${i + 1}`,
    optional: Boolean(p.initializer || p.questionToken),
    handler: false,
  }));
}

function hooksIn(ts, fn) {
  const found = [];
  const visit = (node) => {
    if (ts.isCallExpression(node) && ts.isIdentifier(node.expression) && /^use[A-Z]/.test(node.expression.text)) {
      found.push({ hook: node.expression.text, arg: node.arguments[0]?.getText() ?? null });
    }
    ts.forEachChild(node, visit);
  };
  ts.forEachChild(fn, visit);
  return found;
}

function importsOf(ts, sf) {
  const found = {};
  for (const st of sf.statements.filter((s) => ts.isImportDeclaration(s) && s.importClause)) {
    const clause = st.importClause;
    const names = [clause.name, ...(clause.namedBindings?.elements?.map((e) => e.name) ?? [])].filter(Boolean);
    names.forEach((n) => (found[n.text] = st.moduleSpecifier.text));
  }
  return found;
}

function isAsync(ts, fn) {
  return Boolean(ts.getCombinedModifierFlags(fn) & ts.ModifierFlags.Async);
}

export function shape(ts, file, name) {
  const found = unit(ts, file, name);
  const sf = found.node.getSourceFile();
  const { program } = project(ts, file);
  const typed = inProgram(ts, program, file, found.node);
  const fn = typed ?? found.node;
  const checker = typed ? program.getTypeChecker() : null;
  const takes = found.kind === "component" ? props(ts, checker, fn.parameters[0]) : parameters(ts, fn);
  return {
    name,
    kind: found.kind,
    node: fn,
    exported: exportKind(ts, sf, name, declarationOf(ts, found.node)),
    params: takes,
    async: isAsync(ts, fn),
    hooks: hooksIn(ts, fn),
    imports: importsOf(ts, sf),
  };
}
