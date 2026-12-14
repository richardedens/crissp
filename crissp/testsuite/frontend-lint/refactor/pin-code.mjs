// crissp (E11-F10-05): the parts of the test pin writes that every kind shares: its imports, its runner's names,
// the wrapper of the providers it needs, and the file put together.
//
//   new Imports()                  add(module, name), addDefault(module, name), addType(module, name), lines() (the
//                                  packages first, then the project's own files)
//   runner(name, imports)          {fn(): a mock function's code, use(...names): the runner's names, imported for
//                                  vitest (jest has them as globals)}
//   wrapper(wrappers, typed, imports)  the lines of a Wrapper component around the test's render, or none
//   file(parts)                    the test's code from {imports, declarations, wrapper, body}
//   specifier(from, to)            the import specifier of the file to, from the file from

import path from "node:path";

export class Imports {
  constructor() {
    this.modules = new Map();
  }

  entry(module) {
    if (!this.modules.has(module)) {
      this.modules.set(module, { named: new Set(), types: new Set(), fallback: null });
    }
    return this.modules.get(module);
  }

  add(module, name) {
    this.entry(module).named.add(name);
  }

  addDefault(module, name) {
    this.entry(module).fallback = name;
  }

  addType(module, name) {
    this.entry(module).types.add(name);
  }

  lines() {
    const lines = [];
    const local = ([module]) => module.startsWith(".");
    const ordered = [...this.modules].sort((a, b) => Number(local(a)) - Number(local(b)));
    for (const [module, { named, types, fallback }] of ordered) {
      const braces = named.size ? `{ ${[...named].join(", ")} }` : "";
      const what = [fallback, braces].filter(Boolean).join(", ");
      if (what) {
        lines.push(`import ${what} from ${JSON.stringify(module)};`);
      }
      if (types.size) {
        lines.push(`import type { ${[...types].join(", ")} } from ${JSON.stringify(module)};`);
      }
    }
    return lines;
  }
}

const RUNNERS = { vitest: { mock: "vi", module: "vitest" }, jest: { mock: "jest", module: null } };

export function runner(name, imports) {
  const { mock, module } = RUNNERS[name];
  const use = (...names) => module && names.forEach((n) => imports.add(module, n));
  const fn = () => {
    use(mock);
    return `${mock}.fn()`;
  };
  return { fn, use };
}

export function wrapper(wrappers, typed, imports) {
  if (!wrappers.length) {
    return [];
  }
  if (typed) {
    imports.addType("react", "ReactNode");
  }
  const pad = (n) => "  ".repeat(n + 2);
  const opened = wrappers.map((w, i) => pad(i) + w.open);
  const closed = wrappers.map((w, i) => pad(i) + w.close).reverse();
  return [
    `function Wrapper({ children }${typed ? ": { children: ReactNode }" : ""}) {`,
    "  return (",
    ...opened,
    `${pad(wrappers.length)}{children}`,
    ...closed,
    "  );",
    "}",
  ];
}

export function file({ imports, declarations, wrapper: around, body }) {
  const blocks = [imports.lines(), declarations, around, body].filter((b) => b.length);
  return `${blocks.map((b) => b.join("\n")).join("\n\n")}\n`;
}

export function specifier(from, to) {
  const bare = to.slice(0, to.length - path.extname(to).length);
  const relative = path.relative(path.dirname(from), bare).split(path.sep).join("/");
  return relative.startsWith(".") ? relative : `./${relative}`;
}
