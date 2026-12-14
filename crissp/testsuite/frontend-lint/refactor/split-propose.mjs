// crissp (E11-F10-06): where a function or component divides by responsibility, before it is split. Nothing is written.
//   propose(ts, file, name)  {unit, groups, rest, one}: the statements grouped by what they share (the state, refs and
//                            values one declares and another reads), each group named as what it becomes (a hook, a
//                            sub-component, a pure helper, an API call), with its inputs, outputs and estimated score;
//                            what is left; and one: why it stays one when nothing divides without handing values on.
//                            A part's lines: [start, end], or [[start, end], …] when it is not one block
import { connected, declaredIn, declares, params, reads } from "./split-graph.mjs";
import { FAMILY, apiCalls, branches, domainWord, statementKind } from "./split-kinds.mjs";
import { measure } from "./split-score.mjs";
import { unit } from "./ts.mjs";

const WRAPPER = 2; // a part that moves gets a signature and a closing line
const cap = (word) => word.charAt(0).toUpperCase() + word.slice(1);

function itemsOf(ts, fn, unitKind) {
  const block = ts.isBlock(fn.body);
  return (block ? [...fn.body.statements] : [fn.body]).map((node) => ({
    node,
    kind: block ? statementKind(ts, node, unitKind) : "rest",
    declares: declares(ts, node),
    reads: reads(ts, [node]),
  }));
}

const shares = (a, b) => a.declares.some((name) => b.reads.includes(name));
const linked = (a, b) => FAMILY[a.kind] === FAMILY[b.kind] && (shares(a, b) || shares(b, a));

function statementParts(items) {
  const movable = items.filter((i) => i.kind !== "rest");
  const queries = movable.filter((i) => i.kind === "api").map((i) => ({ kind: "api", items: [i], query: true }));
  const joined = connected(movable.filter((i) => i.kind !== "api"), linked).map((group) => ({
    kind: group.some((i) => i.kind === "state" || i.kind === "effect") ? "hook" : "helper",
    items: group,
  }));
  return [...joined, ...queries].map((part) => ({ ...part, roots: part.items.map((i) => i.node), params: [] }));
}

function apiParts(ctx, items) {
  const roots = items.filter((i) => i.kind !== "api").map((i) => i.node);
  return apiCalls(ctx.ts, roots, ctx.known).map(({ root, call }) => ({ kind: "api", items: [], roots: [root], call, params: [] }));
}

function jsxParts(ctx, items) {
  const roots = items.filter((i) => i.kind === "rest").map((i) => i.node);
  return branches(ctx.ts, roots).map((b) => ({ kind: "component", items: [], roots: [b.root], params: b.params, branch: b }));
}

function worth(ctx, part) {
  if (part.kind === "hook" || part.kind === "api") {
    return true;
  }
  const { complexity, lines } = measure(ctx.ts, ctx.sf, { roots: part.roots });
  return lines >= 3 || complexity >= 2;
}

const firstLine = (ctx, part) => Math.min(...part.roots.map((r) => ctx.sf.getLineAndCharacterOfPosition(r.getStart(ctx.sf)).line));

function inside(ctx, part, other) {
  const [start, end] = [part.roots[0].getStart(ctx.sf), part.roots.at(-1).getEnd()];
  return other !== part && other.roots.every((r) => r.getStart(ctx.sf) >= start && r.getEnd() <= end);
}

function lines(ctx, part) {
  const { sf } = ctx;
  const all = part.roots.flatMap((r) => {
    const [a, b] = [r.getStart(sf), r.getEnd()].map((at) => sf.getLineAndCharacterOfPosition(at).line + 1);
    return Array.from({ length: b - a + 1 }, (_, i) => a + i);
  });
  const runs = [];
  [...new Set(all)].sort((a, b) => a - b).forEach((n) => {
    const run = runs.at(-1);
    return run && run[1] + 1 === n ? (run[1] = n) : runs.push([n, n]);
  });
  return runs.length === 1 ? runs[0] : runs; // [start, end], or a list of them where it is not one block
}

function inputs(ctx, part) {
  const known = new Set([...ctx.known, ...part.params]);
  const own = declaredIn(ctx.ts, part.roots);
  return reads(ctx.ts, part.roots).filter((name) => known.has(name) && !own.has(name));
}

function tagOf(ts, root) {
  const opening = ts.isJsxElement(root) ? root.openingElement : root;
  return ts.isJsxFragment(root) ? "<>" : `<${opening.tagName.getText()}>`;
}

function outputs(ctx, part) {
  if (part.kind === "component") {
    return [tagOf(ctx.ts, part.roots[0])];
  }
  if (part.call) {
    return ["response"];
  }
  const outside = new Set(reads(ctx.ts, [ctx.fn], part.roots));
  return part.items.flatMap((i) => i.declares).filter((name) => outside.has(name));
}

const hookName = (ctx, part, facts) =>
  `use${cap(part.items.find((i) => i.kind === "state")?.declares[0] ?? facts.inputs[0] ?? ctx.name)}`;
const helperName = (ctx, part, facts) => `compute${cap(facts.outputs[0] ?? part.items[0].declares[0] ?? ctx.name)}`;
const componentName = (_ctx, part) => `${cap(part.branch.word)}${part.branch.kind === "list" ? "Item" : "View"}`;

function apiName(ctx, part) {
  const word = domainWord(ctx.ts, part.call ?? part.roots[0]) ?? part.items[0]?.declares[0] ?? ctx.name;
  return part.call ? `fetch${cap(word)}` : `use${cap(word)}Query`;
}

const NAMES = { hook: hookName, helper: helperName, api: apiName, component: componentName };

function describe(ctx, part, all) {
  const skip = all.filter((other) => inside(ctx, part, other)).map((other) => other.roots);
  const score = measure(ctx.ts, ctx.sf, { roots: part.roots, skip });
  const facts = { inputs: inputs(ctx, part), outputs: outputs(ctx, part) };
  const name = NAMES[part.kind](ctx, part, facts);
  return { kind: part.kind, name, lines: lines(ctx, part), ...facts, score: { ...score, lines: score.lines + WRAPPER } };
}

function oneness(ctx, kept, items) {
  if (kept.length === 0) {
    return `nothing in ${ctx.name} stands apart: what it does is too small or too entangled to divide; simplify it inside (guard clauses, a table)`;
  }
  const [only] = kept;
  const alone = items.every((i) => i.kind === "rest" || only.items.includes(i));
  if (ctx.unit.kind === "component" || kept.length > 1 || only.kind !== "helper" || !alone) {
    return null;
  }
  const shared = only.items.flatMap((i) => i.declares).slice(0, 4).join(", ");
  return `its statements all share ${shared}: one responsibility; dividing it would only hand them on (part1/part2). Simplify it inside: guard clauses, a table`;
}

export function propose(ts, file, name) {
  const found = unit(ts, file, name);
  const fn = found.node;
  const items = itemsOf(ts, fn, found.kind);
  const known = new Set([...params(ts, fn), ...items.flatMap((i) => i.declares)]);
  const ctx = { ts, sf: fn.getSourceFile(), fn, known, name, unit: found };
  const parts = [...statementParts(items), ...apiParts(ctx, items), ...jsxParts(ctx, items)];
  const kept = parts.filter((part) => worth(ctx, part)).sort((a, b) => firstLine(ctx, a) - firstLine(ctx, b));
  const one = oneness(ctx, kept, items);
  const groups = one ? [] : kept;
  return {
    unit: { name, kind: found.kind, lines: [found.start, found.end], score: measure(ts, ctx.sf, { roots: [fn] }) },
    groups: groups.map((part) => describe(ctx, part, groups)),
    rest: { score: measure(ts, ctx.sf, { roots: [fn], skip: groups.map((part) => part.roots) }) },
    one,
  };
}
