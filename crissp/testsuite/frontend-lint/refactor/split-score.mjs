// crissp (E11-F10-06): the estimated score of a part of a function, as the lint counts it, before it is split.
//   measure(ts, sf, {roots, skip})  {complexity, cognitive, lines} of the roots, without the parts in skip (each a
//                                   node or a list of nodes; a part keeps its first line: the call that takes its place)
// complexity: 1 and one per branch (if, ?:, a loop, case, catch, &&, ||, ??); cognitive: one per structure and one
// more per level it is nested in (a nested function nests too), one per else and per run of logical operators;
// lines: the code lines, blank lines and comments left out.

const DECISION = ["IfStatement", "ConditionalExpression", "ForStatement", "ForInStatement", "ForOfStatement",
  "WhileStatement", "DoStatement", "CaseClause", "CatchClause"];
const STRUCTURE = ["IfStatement", "ConditionalExpression", "ForStatement", "ForInStatement", "ForOfStatement",
  "WhileStatement", "DoStatement", "SwitchStatement", "CatchClause"];
const FUNCTION = ["ArrowFunction", "FunctionExpression", "FunctionDeclaration", "MethodDeclaration"];
const LOGICAL = ["AmpersandAmpersandToken", "BarBarToken", "QuestionQuestionToken"];

function kinds(ts, names) {
  return new Set(names.map((name) => ts.SyntaxKind[name]));
}

function tables(ts) {
  const structure = kinds(ts, STRUCTURE);
  const functions = kinds(ts, FUNCTION);
  return { decision: kinds(ts, DECISION), structure, functions, nests: new Set([...structure, ...functions]),
    logical: kinds(ts, LOGICAL) };
}

function operator(ts, table, node) {
  return ts.isBinaryExpression(node) && table.logical.has(node.operatorToken.kind) ? node.operatorToken.kind : null;
}

function isElseIf(ts, node) {
  return ts.isIfStatement(node) && ts.isIfStatement(node.parent) && node.parent.elseStatement === node;
}

function cognitive(ts, table, node, nesting) {
  if (isElseIf(ts, node)) {
    return 1;
  }
  if (table.structure.has(node.kind)) {
    const plainElse = ts.isIfStatement(node) && node.elseStatement && !ts.isIfStatement(node.elseStatement);
    return 1 + nesting + (plainElse ? 1 : 0);
  }
  const op = operator(ts, table, node);
  return op && operator(ts, table, node.parent) !== op ? 1 : 0;
}

function span(sf, node) {
  const first = sf.getLineAndCharacterOfPosition(node.getStart(sf)).line + 1;
  const last = sf.getLineAndCharacterOfPosition(node.getEnd()).line + 1;
  return Array.from({ length: last - first + 1 }, (_, i) => first + i);
}

function spans(sf, nodes) {
  return [...new Set(nodes.flatMap((node) => span(sf, node)))].sort((a, b) => a - b);
}

function codeLines(sf, roots, skip) {
  const text = sf.text.split("\n");
  const held = new Set(spans(sf, roots));
  skip.flatMap((part) => spans(sf, [part].flat()).slice(1)).forEach((n) => held.delete(n));
  const code = (n) => {
    const line = text[n - 1].trim();
    return line !== "" && !/^(\/\/|\/\*|\*)/.test(line);
  };
  return [...held].filter(code);
}

export function measure(ts, sf, { roots, skip = [] }) {
  const table = tables(ts);
  const skipped = new Set(skip.flat());
  const top = new Set(roots.filter((root) => table.functions.has(root.kind))); // the function measured nests nothing
  const score = { complexity: 1, cognitive: 0 };
  const visit = (node, nesting) => {
    if (skipped.has(node)) {
      return;
    }
    const branch = table.decision.has(node.kind) || operator(ts, table, node) !== null;
    score.complexity += branch ? 1 : 0;
    score.cognitive += cognitive(ts, table, node, nesting);
    const deeper = table.nests.has(node.kind) && !top.has(node) ? nesting + 1 : nesting;
    ts.forEachChild(node, (child) => visit(child, deeper));
  };
  roots.forEach((root) => visit(root, 0));
  return { ...score, lines: codeLines(sf, roots, skip).length };
}
