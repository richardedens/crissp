// crissp (E11-F10-07): a top-level function, component, hook or type taken out into a new or existing file, by
// TypeScript's own refactor "Move to file": the imports it needs come along, it is exported there, and every file that
// used it (the source file too, when it still does) imports it from there. Nothing here writes (move-edits.mjs).
//
//   names(ts, statement)               the names a top-level statement declares
//   extracted(ts, request, root)       request {file, name, to, check?}: {edits, files, gone, worse?}
import path from "node:path";
import process from "node:process";
import { Refusal } from "./ts.mjs";
import { PREFERENCES, answered, format, inProject, scope, service } from "./move-edits.mjs";

const MOVE = "Move to file";

const declaresOne = (ts, s) =>
  ts.isFunctionDeclaration(s) || ts.isClassDeclaration(s) || ts.isInterfaceDeclaration(s) || ts.isTypeAliasDeclaration(s) || ts.isEnumDeclaration(s);

export function names(ts, statement) {
  if (ts.isVariableStatement(statement)) {
    return statement.declarationList.declarations.map((d) => d.name).filter(ts.isIdentifier).map((n) => n.text);
  }
  return declaresOne(ts, statement) && statement.name ? [statement.name.text] : [];
}

function topLevel(ts, sf, name, file) {
  const hit = sf.statements.find((s) => names(ts, s).includes(name));
  if (!hit) {
    const there = sf.statements.flatMap((s) => names(ts, s)).join(", ") || "none";
    throw new Refusal(`There is no top-level ${name} in ${file}; there are: ${there}`);
  }
  return hit;
}

function movable(ls, file, range) {
  const offered = ls.getApplicableRefactors(file, range, PREFERENCES, undefined, undefined, true);
  return offered.some((r) => r.name === MOVE);
}

export function extracted(ts, { file, name, to, check = false }, root = process.cwd()) {
  const source = path.resolve(root, file);
  const target = path.resolve(root, to);
  if (source === target) {
    throw new Refusal(`${name} cannot be extracted into the file it is in (${file})`);
  }
  const where = scope(ts, source, root);
  inProject(where, source, file);
  const ls = service(ts, where);
  const sf = ls.getProgram().getSourceFile(source);
  const statement = topLevel(ts, sf, name, file);
  const range = { pos: statement.getStart(sf), end: statement.getEnd() };
  if (!movable(ls, source, range)) {
    throw new Refusal(`TypeScript has no move for ${name} in ${file}`);
  }
  const { edits } = ls.getEditsForRefactor(source, format(ts), range, MOVE, MOVE, PREFERENCES, { targetFile: target });
  return answered(ts, { scope: where, ls, edits, check });
}
