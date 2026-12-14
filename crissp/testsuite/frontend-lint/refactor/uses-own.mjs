// crissp (E11-F10-04): what a unit itself depends on, read from its syntax.
//   imports(ts, sf)       the module specifiers its file imports, in order
//   hooks(ts, fn)         the hooks it calls (useX(…), React.useX(…)), in order, once each
//   api(ts, sf, fn)       its API calls: fetch, axios and the like, a query client's hooks, and a call on anything
//                         imported from an api, client, generated or sdk module: [{call, line}]
import { kindOf } from "./ts.mjs";
import { clip } from "./uses-passes.mjs";

const API_CALLS = new Set(["fetch", "useQuery", "useMutation", "useInfiniteQuery", "useSuspenseQuery", "useSWR", "useSWRMutation"]);
const API_ROOTS = new Set(["axios", "ky", "$fetch", "ofetch", "superagent"]);
const CLIENT_MODULE = /(^|[/@.-])(api|apis|client|clients|generated|sdk)([/.-]|$)/i;
const CALL_TEXT = 80;

export function imports(ts, sf) {
  const specifiers = sf.statements.filter((s) => ts.isImportDeclaration(s)).map((s) => s.moduleSpecifier.text);
  return [...new Set(specifiers)];
}

function calls(ts, node) {
  const found = [];
  const visit = (at) => {
    if (ts.isCallExpression(at)) {
      found.push(at);
    }
    ts.forEachChild(at, visit);
  };
  ts.forEachChild(node, visit);
  return found;
}

function calleeName(ts, expression) {
  if (ts.isIdentifier(expression)) {
    return expression.text;
  }
  return ts.isPropertyAccessExpression(expression) ? expression.name.text : "";
}

// the identifier a callee starts with (axios in axios.get, api in api.orders.list), never through a call
function calleeRoot(ts, expression) {
  let at = expression;
  while (ts.isPropertyAccessExpression(at)) {
    at = at.expression;
  }
  return ts.isIdentifier(at) ? at.text : "";
}

export function hooks(ts, fn) {
  const names = calls(ts, fn).map((c) => calleeName(ts, c.expression)).filter((name) => kindOf(name) === "hook");
  return [...new Set(names)];
}

// local name → the module it is imported from
function importedFrom(ts, sf) {
  const from = new Map();
  for (const statement of sf.statements.filter((s) => ts.isImportDeclaration(s) && s.importClause)) {
    const clause = statement.importClause;
    const named = clause.namedBindings;
    const names = [clause.name, named && ts.isNamespaceImport(named) ? named.name : null];
    names.push(...(named && ts.isNamedImports(named) ? named.elements.map((e) => e.name) : []));
    names.filter(Boolean).forEach((name) => from.set(name.text, statement.moduleSpecifier.text));
  }
  return from;
}

function isApi(ts, expression, from) {
  const root = calleeRoot(ts, expression);
  return API_CALLS.has(calleeName(ts, expression)) || API_ROOTS.has(root) || CLIENT_MODULE.test(from.get(root) ?? "");
}

export function api(ts, sf, fn) {
  const from = importedFrom(ts, sf);
  return calls(ts, fn)
    .filter((c) => isApi(ts, c.expression, from))
    .map((c) => ({ call: clip(c.getText(), CALL_TEXT), line: sf.getLineAndCharacterOfPosition(c.getStart(sf)).line + 1 }));
}
