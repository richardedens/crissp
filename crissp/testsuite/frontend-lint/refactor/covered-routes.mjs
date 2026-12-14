// crissp (E11-F10-03): the routes and screens of a file, as far as the project's code says them. Read are:
//   - a JSX <Route path="…" element={<X />} /> (or component={X}, Component={X});
//   - an object { path: "…", element: <X />, component: X, Component: X or lazy: () => import("…") };
//   - a Next.js file route (app/…/page.tsx, pages/…), when the project uses Next.js.
// X counts when it is imported from the file (directly, through an alias, or through a barrel that reaches it and
// re-exports a name the file declares), declared in it, or lazy(() => import("…")) of it. A nested route's path is
// as written (relative to its parent).
//
//   fileRoute(rel)                     a Next.js file's route ("/orders/[id]"), or null
//   screens(file, components)          the screen names a file is: "order-details" for OrderDetailsPage.tsx
//   routesIn(ts, file)                 the routes a file declares: [{path, name?, spec?}]
//   routesTo(ts, ask)                  the routes that render ask.target: [{path, file}]
import { existsSync, readFileSync } from "node:fs";
import path from "node:path";
import { resolve } from "./covered-graph.mjs";
import { source } from "./ts.mjs";

const RENDERS = ["element", "component", "Component", "lazy"];
const NEXT = ["next.config.js", "next.config.mjs", "next.config.ts"];

export function fileRoute(rel) {
  const parts = rel.split("/");
  const at = Math.max(parts.lastIndexOf("app"), parts.lastIndexOf("pages"));
  const name = parts.at(-1).replace(/\.[^.]+$/, "");
  const folders = parts.slice(at + 1, -1).filter((part) => !/^\(.*\)$/.test(part));
  const app = parts[at] === "app";
  if (at < 0 || (app && name !== "page") || name.startsWith("_")) {
    return null;
  }
  const page = app || name === "index" ? [] : [name];
  return `/${[...folders, ...page].join("/")}`;
}

function manifest(root) {
  try {
    return JSON.parse(readFileSync(path.join(root, "package.json"), "utf8"));
  } catch {
    return {}; // none, or not JSON: no dependencies said
  }
}

export function isNext(root) {
  const said = manifest(root);
  const uses = { ...said.dependencies, ...said.devDependencies };
  return "next" in uses || NEXT.some((name) => existsSync(path.join(root, name)));
}

const kebab = (name) => name.replace(/([a-z0-9])([A-Z])/g, "$1-$2").toLowerCase();
const screenOf = (name) => kebab(name).replace(/-(?:page|screen|view)$/, "");

export function screens(file, components) {
  const stem = path.basename(file).replace(/\.[^.]+$/, "");
  const named = /^[A-Z]/.test(stem) ? [stem, ...components] : components;
  return [...new Set(named.map(screenOf))];
}

const text = (ts, node) => {
  if (node && ts.isJsxExpression(node)) {
    return text(ts, node.expression);
  }
  return node && ts.isStringLiteralLike(node) ? node.text : null;
};

// the specifier of the first import("…") in node, or null
export function dynamicImport(ts, node) {
  if (ts.isCallExpression(node) && node.expression.kind === ts.SyntaxKind.ImportKeyword) {
    return text(ts, node.arguments[0]);
  }
  return ts.forEachChild(node, (child) => dynamicImport(ts, child)) ?? null;
}

const UNWRAP = [
  [(ts, n) => ts.isJsxExpression(n), (n) => n.expression],
  [(ts, n) => ts.isJsxElement(n), (n) => n.openingElement],
  [(ts, n) => ts.isJsxSelfClosingElement(n) || ts.isJsxOpeningElement(n), (n) => n.tagName],
];

// what a route's element, component or lazy renders: {name} of an identifier, or {spec} of an import("…")
function rendered(ts, node) {
  const inner = UNWRAP.find(([is]) => is(ts, node));
  if (inner) {
    return rendered(ts, inner[1](node));
  }
  if (ts.isIdentifier(node)) {
    return { name: node.text };
  }
  const spec = dynamicImport(ts, node);
  return spec ? { spec } : null;
}

const property = (ts, p) => (ts.isShorthandPropertyAssignment(p) ? [p.name.text, p.name] : [p.name?.text, p.initializer]);
const attribute = (ts, a) => [a.name.getText(), a.initializer];

// a route's properties by name: an object literal's, or a <Route>'s attributes; null for anything else
function pairs(ts, node) {
  if (ts.isObjectLiteralExpression(node)) {
    const own = node.properties.filter((p) => ts.isPropertyAssignment(p) || ts.isShorthandPropertyAssignment(p));
    return new Map(own.map((p) => property(ts, p)));
  }
  const tag = ts.isJsxSelfClosingElement(node) || ts.isJsxOpeningElement(node);
  if (!tag || node.tagName.getText() !== "Route") {
    return null;
  }
  return new Map(node.attributes.properties.filter((a) => ts.isJsxAttribute(a)).map((a) => attribute(ts, a)));
}

function route(ts, node) {
  const found = pairs(ts, node);
  const where = found && text(ts, found.get("path"));
  const key = where === null ? undefined : RENDERS.find((name) => found.get(name));
  const target = key && rendered(ts, found.get(key));
  return target ? { path: where, ...target } : null;
}

export function routesIn(ts, file) {
  const found = [];
  const visit = (node) => {
    const hit = route(ts, node);
    if (hit) {
      found.push(hit);
    }
    ts.forEachChild(node, visit);
  };
  visit(source(ts, file));
  return found;
}

function importBindings(ts, statement, bound) {
  const spec = statement.moduleSpecifier.text;
  const clause = statement.importClause;
  if (clause?.name) {
    bound.set(clause.name.text, { spec, imported: "default" });
  }
  const named = clause?.namedBindings;
  for (const element of named && ts.isNamedImports(named) ? named.elements : []) {
    bound.set(element.name.text, { spec, imported: (element.propertyName ?? element.name).text });
  }
}

function lazyBindings(ts, statement, bound) {
  for (const declared of statement.declarationList.declarations) {
    const spec = declared.initializer && dynamicImport(ts, declared.initializer);
    if (spec && ts.isIdentifier(declared.name)) {
      bound.set(declared.name.text, { spec, imported: "default" });
    }
  }
}

// what a file's names are bound to: an import's specifier and name, or a lazy(() => import("…"))'s
export function bindings(ts, file) {
  const bound = new Map();
  for (const statement of source(ts, file).statements) {
    if (ts.isImportDeclaration(statement)) {
      importBindings(ts, statement, bound);
    } else if (ts.isVariableStatement(statement)) {
      lazyBindings(ts, statement, bound);
    }
  }
  return bound;
}

// does a route of file render ask.target? ask: {target, reached, names, options}; bound: the file's bindings
function renders(ts, { file, bound: names }, hit, ask) {
  const bound = hit.spec ? { spec: hit.spec, imported: "default" } : names.get(hit.name);
  if (!bound) {
    return file === ask.target && ask.names.has(hit.name);
  }
  const from = resolve(ts, bound.spec, file, ask.options);
  return from === ask.target || (ask.reached.has(from) && ask.names.has(bound.imported));
}

const mayRoute = (file) => /\bpath\b/.test(readFileSync(file, "utf8"));

function routesOf(ts, file, ask) {
  const declared = routesIn(ts, file);
  const here = { file, bound: declared.length ? bindings(ts, file) : new Map() };
  return declared.filter((hit) => renders(ts, here, hit, ask)).map((hit) => ({ path: hit.path, file }));
}

// ask: {files, target, reached, names, options, root}
export function routesTo(ts, ask) {
  const found = ask.files.filter(mayRoute).flatMap((file) => routesOf(ts, file, ask));
  const own = isNext(ask.root) && fileRoute(path.relative(ask.root, ask.target).split(path.sep).join("/"));
  return own ? [{ path: own, file: ask.target }, ...found] : found;
}
