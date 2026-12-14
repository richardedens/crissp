// crissp (E11-F10-07): a file moved through TypeScript's language service, and what move.mjs and extract.mjs share.
// Nothing here writes: the answer holds the edits and the new texts, and lib/refactor_move.py writes them (or not).
//
//   scope(ts, file, root)        the files and options the file is checked with: its tsconfig's project, or, with no
//                                tsconfig above it, every frontend file under the project's folder
//   service(ts, scope, texts)    a language service over them; texts: what differs from the disk (null: gone)
//   applied(text, changes)       TypeScript's text changes applied to a text
//   hunks(text, changes)         the changed lines: [{line, old, new}], lines from 1
//   answered(ts, plan)           the answer of a move or an extract: {edits, files, gone, worse?}
//   moved(ts, request, root)     request {file, to, check?}: the file moved and every import of it rewritten
import { existsSync, readdirSync } from "node:fs";
import path from "node:path";
import process from "node:process";
import { Refusal, project } from "./ts.mjs";

const FRONTEND = new Set([".ts", ".tsx", ".mts", ".cts", ".js", ".jsx", ".mjs", ".cjs"]);
const SKIP = new Set(["node_modules", "dist", "build", "coverage"]);
const LOOSE = { allowJs: true, jsx: 4 }; // as ts.mjs's project() without a tsconfig: JavaScript too, JSX as react-jsx
export const PREFERENCES = { allowTextChangesInNewFiles: true, importModuleSpecifierPreference: "relative" };

export function format(ts) {
  return { ...ts.getDefaultFormatCodeSettings("\n"), indentSize: 2, tabSize: 2, convertTabsToSpaces: true };
}

const isFrontend = (file) => FRONTEND.has(path.extname(file));
const named = (root, file) => path.relative(root, file).split(path.sep).join("/");

function frontendFiles(dir) {
  return readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
    const at = path.join(dir, entry.name);
    if (entry.isDirectory()) {
      return entry.name.startsWith(".") || SKIP.has(entry.name) ? [] : frontendFiles(at);
    }
    return isFrontend(at) ? [at] : [];
  });
}

export function scope(ts, file, root) {
  const found = project(ts, file);
  if (found.config) {
    return { root, files: found.files, options: found.options };
  }
  return { root, files: frontendFiles(root), options: LOOSE };
}

export function inProject(where, file, asked) {
  if (!where.files.includes(file)) {
    throw new Refusal(`${asked} is not in the project (not one of its tsconfig's files, or no frontend file)`);
  }
}

// a folder is there when it is on the disk, or when a new text is in it (a file moved into a new folder)
function folders(ts, texts) {
  const made = [...texts].filter(([, text]) => text !== null).map(([file]) => path.dirname(file));
  return (dir) => ts.sys.directoryExists(dir) || made.some((d) => d === dir || d.startsWith(dir + path.sep));
}

export function service(ts, { root, files, options }, texts = new Map()) {
  const exists = (f) => (texts.has(f) ? texts.get(f) !== null : ts.sys.fileExists(f));
  const read = (f) => (texts.has(f) ? texts.get(f) ?? undefined : ts.sys.readFile(f));
  return ts.createLanguageService({
    getScriptFileNames: () => files,
    getScriptVersion: () => "0",
    getScriptSnapshot: (f) => (exists(f) ? ts.ScriptSnapshot.fromString(read(f)) : undefined),
    getCurrentDirectory: () => root,
    getCompilationSettings: () => options,
    getDefaultLibFileName: ts.getDefaultLibFilePath,
    fileExists: exists,
    readFile: read,
    readDirectory: ts.sys.readDirectory,
    directoryExists: folders(ts, texts),
    getDirectories: ts.sys.getDirectories,
  });
}

export function applied(text, changes) {
  const fromTheEnd = [...changes].sort((a, b) => b.span.start - a.span.start);
  return fromTheEnd.reduce((t, { span, newText }) => t.slice(0, span.start) + newText + t.slice(span.start + span.length), text);
}

const lineStart = (text, at) => (at === 0 ? 0 : text.lastIndexOf("\n", at - 1) + 1);

function lineEnd(text, at) {
  const end = text.indexOf("\n", at);
  return end === -1 ? text.length : end;
}

// the changes grouped by the lines they touch: changes on one line, or on lines that overlap, are one hunk
function grouped(text, changes) {
  const groups = [];
  for (const change of [...changes].sort((a, b) => a.span.start - b.span.start)) {
    const from = lineStart(text, change.span.start);
    const to = lineEnd(text, change.span.start + change.span.length);
    const last = groups.at(-1);
    if (last && from <= last.to) {
      last.to = Math.max(last.to, to);
      last.changes.push(change);
    } else {
      groups.push({ from, to, changes: [change] });
    }
  }
  return groups;
}

export function hunks(text, changes) {
  return grouped(text, changes).map(({ from, to, changes: group }) => ({
    line: text.slice(0, from).split("\n").length,
    old: text.slice(from, to),
    new: applied(text.slice(from, to), group.map((c) => ({ ...c, span: { ...c.span, start: c.span.start - from } }))),
  }));
}

// one FileTextChanges per file (a refactor may answer a file twice), with its text before and after
function changed(ts, edits, move) {
  const byFile = new Map();
  for (const { fileName, textChanges, isNewFile } of edits) {
    const seen = byFile.get(fileName) ?? { fileName, changes: [], created: Boolean(isNewFile) };
    seen.changes.push(...textChanges);
    byFile.set(fileName, seen);
  }
  const files = [...byFile.values()].map(({ fileName, changes, created }) => {
    const was = created ? "" : (ts.sys.readFile(fileName) ?? "");
    const from = move && fileName === move.from ? fileName : null;
    return { file: from ? move.to : fileName, from, was, changes, created, text: applied(was, changes) };
  });
  if (move && !byFile.has(move.from)) {
    const was = ts.sys.readFile(move.from);
    files.push({ file: move.to, from: move.from, was, changes: [], created: false, text: was });
  }
  return files;
}

function messages(ts, program, root) {
  return ts.getPreEmitDiagnostics(program).map((d) => {
    const line = d.file ? `:${d.file.getLineAndCharacterOfPosition(d.start).line + 1}` : "";
    const where = d.file ? named(root, d.file.fileName) + line : "the project";
    return { where, message: ts.flattenDiagnosticMessageText(d.messageText, " ") };
  });
}

// the errors after that were not there before, by their message (an error that moves with its code is the same one)
export function worse(before, after) {
  const seen = new Map();
  for (const { message } of before) {
    seen.set(message, (seen.get(message) ?? 0) + 1);
  }
  const fresh = after.filter(({ message }) => {
    const left = seen.get(message) ?? 0;
    seen.set(message, left - 1);
    return left <= 0;
  });
  return fresh.map(({ where, message }) => `${where}: ${message}`);
}

function after(ts, where, files, move) {
  const texts = new Map(files.map((f) => [f.file, f.text]));
  if (move) {
    texts.set(move.from, null);
  }
  const names = new Set([...where.files.filter((f) => texts.get(f) !== null), ...files.map((f) => f.file).filter(isFrontend)]);
  return service(ts, { ...where, files: [...names] }, texts);
}

export function answered(ts, { scope: where, ls, edits, move, check }) {
  const files = changed(ts, edits, move);
  const answer = {
    edits: files.map((f) => ({
      file: named(where.root, f.file),
      ...(f.from && { from: named(where.root, f.from) }),
      ...(f.created && { created: true }),
      hunks: f.created ? [] : hunks(f.was, f.changes),
    })),
    files: files.map((f) => ({ file: named(where.root, f.file), text: f.text })),
    gone: move ? [named(where.root, move.from)] : [],
  };
  if (check) {
    const before = messages(ts, ls.getProgram(), where.root);
    answer.worse = worse(before, messages(ts, after(ts, where, files, move).getProgram(), where.root));
  }
  return answer;
}

export function moved(ts, { file, to, check = false }, root = process.cwd()) {
  const from = path.resolve(root, file);
  const target = path.resolve(root, to);
  const where = scope(ts, from, root);
  inProject(where, from, file);
  if (existsSync(target)) {
    throw new Refusal(`${to} is already there: a move never overwrites a file`);
  }
  const ls = service(ts, where);
  const edits = ls.getEditsForFileRename(from, target, format(ts), PREFERENCES);
  return answered(ts, { scope: where, ls, edits, move: { from, to: target }, check });
}
