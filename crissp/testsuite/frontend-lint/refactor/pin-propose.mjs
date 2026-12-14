// crissp (E11-F10-05): pin's proposal, put together: the unit's shape, the project's runner and folders, the
// callers' values and the providers it needs, then the test of its kind. It writes nothing.
//
//   propose(ts, request, root)   {path, code, check}: where the test goes (from root), its code, and what to check
//                                request: {file (from root), name, uses: the uses tool's callers, or null without it}
import { existsSync } from "node:fs";
import path from "node:path";
import process from "node:process";
import { callsTest } from "./pin-calls.mjs";
import { Imports, file as testFile, runner, specifier, wrapper } from "./pin-code.mjs";
import { componentTest } from "./pin-component.mjs";
import { needs } from "./pin-needs.mjs";
import { testing, testPath } from "./pin-project.mjs";
import { shape as shapeOf } from "./pin-unit.mjs";
import { Values, callers, where } from "./pin-values.mjs";

const TYPED = new Set([".ts", ".tsx", ".mts", ".cts"]);
const CALLERS = 3; // a function or hook: one case per caller, the ones that pass the most

function sourceImport(shape, imports, spec) {
  if (shape.exported === "default") {
    imports.addDefault(spec, shape.name);
    return [];
  }
  imports.add(spec, shape.name);
  return shape.exported ? [] : [`${shape.name} is not exported: export it to test it`];
}

function callerSaid(uses, chosen) {
  if (uses === null || uses === undefined) {
    return "without the uses tool: values from the declaration only";
  }
  if (!chosen.length) {
    return "no caller found: values from the declaration only";
  }
  return `as ${chosen.map(where).join(", ")} ${chosen.length > 1 ? "call" : "calls"} it`;
}

function projectSaid(project, at, root) {
  const said = [];
  if (project.guessed) {
    said.push(`no vitest or jest in package.json: written for ${project.runner}`);
  }
  if (project.setup) {
    said.push(`setup: ${project.setup} (${project.runner} loads it)`);
  }
  if (existsSync(at)) {
    said.push(`${path.relative(root, at)} is there: add these cases to it`);
  }
  return said;
}

function context(project, abs, at, ts) {
  const imports = new Imports();
  return {
    imports,
    values: new Values(ts, TYPED.has(path.extname(at))),
    test: runner(project.runner, imports),
    userEvent: project.userEvent,
    jestDom: project.jestDom,
    router: project.router,
    source: specifier(at, abs),
    from: (module) => (module.startsWith(".") ? specifier(at, path.resolve(path.dirname(abs), module)) : module),
  };
}

export function propose(ts, { file, name, uses }, from = process.cwd()) {
  const root = path.resolve(from);
  const abs = path.resolve(root, file);
  const shape = shapeOf(ts, abs, name);
  const project = testing(abs, root);
  const at = testPath(abs, shape.kind, project);
  const ctx = context(project, abs, at, ts);
  const chosen = callers(uses, shape.kind === "component" ? 1 : CALLERS);
  const exported = sourceImport(shape, ctx.imports, ctx.source);
  const around = needs(shape, ctx);
  const plan = { ts, shape, ctx, use: chosen[0], chosen, wrapped: around.wrappers.length > 0 };
  const written = shape.kind === "component" ? componentTest(plan) : callsTest(plan);
  const code = testFile({
    imports: ctx.imports,
    declarations: ctx.values.declarations(),
    wrapper: wrapper(around.wrappers, TYPED.has(path.extname(at)), ctx.imports),
    body: written.body,
  });
  const check = [callerSaid(uses, chosen), ...projectSaid(project, at, root), ...exported, ...ctx.values.checks];
  return { path: path.relative(root, at), code, check: [...check, ...around.checks, ...written.checks] };
}
