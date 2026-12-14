// crissp (E11-F10-01): what every refactor tool's TypeScript side shares. A tool's script is run by
// lib/refactor_node.py with the frontend-lint kit's pinned TypeScript (CRISSP_KIT: where the kit is installed), reads one
// JSON request on stdin and writes one JSON answer on stdout ({"error": why} for a wrong question). It never prints
// anything else there.
//
//   typescript()          the kit's TypeScript compiler
//   source(ts, file)      a file parsed, its kind from its suffix (.ts, .tsx, .js, .jsx, .mjs, .cjs)
//   units(ts, file)       its functions, components and hooks: {name, kind, start, end, node}, lines from 1, in order
//   unit(ts, file, name)  one of them by name; a Refusal naming the ones there are when it is not there
//   serve(handle)         a script's main: the request in, handle(request) out; a Refusal is the answer's error
//   project(ts, file)     the project the file is in: its tsconfig (the nearest above it, with its paths), its files,
//                         options and a Program; without a tsconfig, the file alone
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import path from "node:path";
import process from "node:process";

export class Refusal extends Error {}

export function typescript(kit = process.env.CRISSP_KIT) {
  if (!kit) {
    throw new Error("CRISSP_KIT is not set: a refactor script runs through crissp's lib/refactor_node.py");
  }
  return createRequire(path.join(kit, "package.json"))("typescript");
}

const KINDS = { ".ts": "TS", ".mts": "TS", ".cts": "TS", ".tsx": "TSX", ".jsx": "JSX" };

export function source(ts, file) {
  const text = readFileSync(file, "utf8");
  const kind = ts.ScriptKind[KINDS[path.extname(file)] ?? "JS"];
  return ts.createSourceFile(file, text, ts.ScriptTarget.Latest, true, kind);
}

export function kindOf(name) {
  if (/^use[A-Z0-9]/.test(name)) {
    return "hook";
  }
  return /^[A-Z]/.test(name) ? "component" : "function";
}

// a function given as a value: () => …, function () {…}, or wrapped once (memo(…), forwardRef(…), useCallback(…))
function functionValue(ts, node) {
  if (!node) {
    return null;
  }
  if (ts.isArrowFunction(node) || ts.isFunctionExpression(node)) {
    return node;
  }
  if (ts.isCallExpression(node)) {
    return node.arguments.map((arg) => functionValue(ts, arg)).find(Boolean) ?? null;
  }
  return null;
}

// the name and the function a node declares, or null
function declared(ts, node) {
  const named = ts.isFunctionDeclaration(node) || ts.isMethodDeclaration(node);
  if (named && node.name && node.body) {
    return { name: node.name.getText(), fn: node };
  }
  if (ts.isVariableDeclaration(node) && ts.isIdentifier(node.name)) {
    const fn = functionValue(ts, node.initializer);
    return fn ? { name: node.name.text, fn } : null;
  }
  return null;
}

function line(sf, at) {
  return sf.getLineAndCharacterOfPosition(at).line + 1;
}

export function units(ts, file) {
  const sf = source(ts, file);
  const found = [];
  const visit = (node) => {
    const hit = declared(ts, node);
    if (hit) {
      const start = line(sf, node.getStart(sf));
      found.push({ name: hit.name, kind: kindOf(hit.name), start, end: line(sf, node.getEnd()), node: hit.fn });
    }
    ts.forEachChild(node, visit);
  };
  visit(sf);
  return found;
}

export function unit(ts, file, name) {
  const all = units(ts, file);
  const hit = all.find((u) => u.name === name);
  if (!hit) {
    const there = all.map((u) => u.name).join(", ") || "none";
    throw new Refusal(`No function, component or hook ${name} in ${file}; there are: ${there}`);
  }
  return hit;
}

async function request(stdin = process.stdin) {
  let text = "";
  for await (const chunk of stdin) {
    text += chunk;
  }
  return JSON.parse(text || "{}");
}

export async function serve(handle, stdin = process.stdin, stdout = process.stdout) {
  let answer;
  try {
    answer = await handle(await request(stdin));
  } catch (err) {
    if (!(err instanceof Refusal)) {
      throw err;
    }
    answer = { error: err.message };
  }
  stdout.write(JSON.stringify(answer));
}

const LOOSE = { allowJs: true, jsx: 4 }; // without a tsconfig: JavaScript too, JSX as react-jsx (ts.JsxEmit.ReactJSX)

export function project(ts, file) {
  const at = path.resolve(file);
  const config = ts.findConfigFile(path.dirname(at), ts.sys.fileExists) ?? null;
  if (!config) {
    return { root: path.dirname(at), config, files: [at], options: LOOSE, program: ts.createProgram([at], LOOSE) };
  }
  const host = { ...ts.sys, onUnRecoverableConfigFileDiagnostic: () => {} };
  const { fileNames, options } = ts.getParsedCommandLineOfConfigFile(config, {}, host);
  return { root: path.dirname(config), config, files: fileNames, options, program: ts.createProgram(fileNames, options) };
}
