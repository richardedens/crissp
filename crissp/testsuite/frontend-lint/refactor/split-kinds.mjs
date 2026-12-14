// crissp (E11-F10-06): what a statement of a component, hook or function is, and the parts of it that stand apart.
//   statementKind(ts, statement, unitKind)   state | effect | handler | value | api | rest (a return stays)
//   FAMILY                                   which kinds may join one group: a hook's, a value's, an API call alone
//   apiCalls(ts, roots, known)               each fetch or axios call with the chain after it that reads nothing of
//                                            the function's own (.then((r) => r.json()) goes along, setX stays)
//   branches(ts, roots)                      the JSX branches of a render: a list's item ({list.map((x) => <li/>)})
//                                            and each side of a condition ({a ? <A/> : <B/>}, {a && <A/>})
//   domainWord(ts, node)                     the last word of the first text in a node ("/api/orders/1": orders)
import { params, reads } from "./split-graph.mjs";

const BY_HOOK = {
  useEffect: "effect",
  useLayoutEffect: "effect",
  useInsertionEffect: "effect",
  useMemo: "value",
  useCallback: "handler",
  useQuery: "api",
  useSuspenseQuery: "api",
  useInfiniteQuery: "api",
  useMutation: "api",
  useSWR: "api",
};
export const FAMILY = { state: "hook", effect: "hook", handler: "hook", value: "value" };
const CLIENTS = new Set(["fetch", "axios"]);
const NOT_DOMAIN = new Set(["api", "http", "https", "www", "v"]);

function isFunction(ts, node) {
  return Boolean(node) && (ts.isArrowFunction(node) || ts.isFunctionExpression(node) || ts.isFunctionDeclaration(node));
}

function unwrap(ts, node) {
  return node && (ts.isParenthesizedExpression(node) || ts.isAwaitExpression(node)) ? unwrap(ts, node.expression) : node;
}

function hookOf(ts, node) {
  const call = unwrap(ts, node);
  if (!call || !ts.isCallExpression(call)) {
    return null;
  }
  const callee = ts.isPropertyAccessExpression(call.expression) ? call.expression.name : call.expression;
  return ts.isIdentifier(callee) && /^use[A-Z0-9]/.test(callee.text) ? callee.text : null;
}

function returns(ts, node) {
  if (ts.isReturnStatement(node)) {
    return true;
  }
  return !isFunction(ts, node) && Boolean(ts.forEachChild(node, (child) => returns(ts, child) || undefined));
}

function byHook(hook, otherwise) {
  if (!hook) {
    return otherwise;
  }
  return BY_HOOK[hook] ?? "state";
}

function declaredKind(ts, statement) {
  const value = statement.declarationList.declarations[0].initializer;
  return isFunction(ts, unwrap(ts, value)) ? "handler" : byHook(hookOf(ts, value), "value");
}

export function statementKind(ts, statement, unitKind) {
  if (returns(ts, statement)) {
    return "rest";
  }
  if (unitKind === "function") {
    return "value";
  }
  if (ts.isFunctionDeclaration(statement)) {
    return "handler";
  }
  if (ts.isVariableStatement(statement)) {
    return declaredKind(ts, statement);
  }
  return ts.isExpressionStatement(statement) ? byHook(hookOf(ts, statement.expression), "value") : "value";
}

function rootName(ts, node) {
  if (ts.isIdentifier(node)) {
    return node.text;
  }
  return ts.isPropertyAccessExpression(node) ? rootName(ts, node.expression) : null;
}

function onward(ts, node, known) {
  if (ts.isAwaitExpression(node.parent)) {
    return node.parent;
  }
  const access = node.parent;
  const call = access.parent;
  const chained = ts.isPropertyAccessExpression(access) && ts.isCallExpression(call) && call.expression === access;
  return chained && !reads(ts, call.arguments).some((name) => known.has(name)) ? call : null;
}

function chain(ts, node, known) {
  const next = onward(ts, node, known);
  return next ? chain(ts, next, known) : node;
}

export function apiCalls(ts, roots, known) {
  const found = [];
  const visit = (node) => {
    if (ts.isCallExpression(node) && CLIENTS.has(rootName(ts, node.expression))) {
      found.push({ root: chain(ts, node, known), call: node });
      return;
    }
    ts.forEachChild(node, visit);
  };
  roots.forEach(visit);
  return found;
}

function isJsx(ts, node) {
  return ts.isJsxElement(node) || ts.isJsxSelfClosingElement(node) || ts.isJsxFragment(node);
}

function rendered(ts, fn) {
  const body = ts.isBlock(fn.body) ? fn.body.statements.find((s) => ts.isReturnStatement(s))?.expression : fn.body;
  const node = body && unwrap(ts, body);
  return node && isJsx(ts, node) ? node : null;
}

function singular(word) {
  return word.endsWith("s") ? word.slice(0, -1) : word;
}

function listItem(ts, e) {
  const mapped = ts.isCallExpression(e) && ts.isPropertyAccessExpression(e.expression) && e.expression.name.text === "map";
  const fn = mapped ? e.arguments[0] : null;
  const root = isFunction(ts, fn) ? rendered(ts, fn) : null;
  if (!root) {
    return [];
  }
  const first = fn.parameters[0];
  const word = first && ts.isIdentifier(first.name) ? first.name.text : singular(rootName(ts, e.expression.expression) ?? "row");
  return [{ root, params: params(ts, fn), word, kind: "list" }];
}

function sides(ts, e) {
  if (ts.isConditionalExpression(e)) {
    return { condition: e.condition, nodes: [e.whenTrue, e.whenFalse] };
  }
  const and = ts.isBinaryExpression(e) && e.operatorToken.kind === ts.SyntaxKind.AmpersandAmpersandToken;
  return and ? { condition: e.left, nodes: [e.right] } : { condition: e, nodes: [] };
}

function conditional(ts, e) {
  const { condition, nodes } = sides(ts, e);
  const word = reads(ts, [condition])[0] ?? "part";
  return nodes.map((n) => unwrap(ts, n)).filter((n) => isJsx(ts, n)).map((root) => ({ root, params: [], word, kind: "view" }));
}

export function branches(ts, roots) {
  const found = [];
  const visit = (node) => {
    const e = ts.isJsxExpression(node) && node.expression ? unwrap(ts, node.expression) : null;
    const hits = e ? [...listItem(ts, e), ...conditional(ts, e)] : [];
    if (hits.length) {
      found.push(...hits);
      return;
    }
    ts.forEachChild(node, visit);
  };
  roots.forEach(visit);
  return found;
}

function literal(ts, node) {
  if (ts.isStringLiteral(node) || ts.isNoSubstitutionTemplateLiteral(node)) {
    return node.text;
  }
  return ts.isTemplateExpression(node) ? [node.head.text, ...node.templateSpans.map((s) => s.literal.text)].join("/") : null;
}

function firstText(ts, node) {
  return literal(ts, node) ?? ts.forEachChild(node, (child) => firstText(ts, child) ?? undefined) ?? null;
}

export function domainWord(ts, node) {
  const words = (firstText(ts, node) ?? "").match(/[A-Za-z]+/g) ?? [];
  return words.filter((w) => !NOT_DOMAIN.has(w.toLowerCase())).pop() ?? null;
}
