// crissp (E11-F10-06): which names a function's statements declare and read, and which statements belong together.
//   bound(ts, name)                    the names a binding declares: x, [a, b], {a, b: c}
//   declares(ts, statement)            the names a statement declares at its own level (const, let, function)
//   declaredIn(ts, nodes)              every name declared anywhere in the nodes (their inner functions too)
//   reads(ts, nodes, skip)             the names the nodes read, in the order they first appear, skip left out
//   params(ts, fn)                     the names of a function's parameters (props destructured too)
//   connected(items, linked)           the items in groups: linked(a, b) joins two, and what is joined stays joined

export function bound(ts, name) {
  if (ts.isIdentifier(name)) {
    return [name.text];
  }
  return name.elements.flatMap((el) => (ts.isOmittedExpression(el) ? [] : bound(ts, el.name)));
}

export function declares(ts, statement) {
  if (ts.isVariableStatement(statement)) {
    return statement.declarationList.declarations.flatMap((d) => bound(ts, d.name));
  }
  return ts.isFunctionDeclaration(statement) && statement.name ? [statement.name.text] : [];
}

export function params(ts, fn) {
  return fn.parameters.flatMap((p) => bound(ts, p.name));
}

export function declaredIn(ts, nodes) {
  const found = new Set();
  const visit = (node) => {
    if (ts.isVariableDeclaration(node) || ts.isParameter(node)) {
      bound(ts, node.name).forEach((name) => found.add(name));
    }
    ts.forEachChild(node, visit);
  };
  nodes.forEach(visit);
  return found;
}

// an identifier that names something rather than reads it: a.b's b, {b: 1}'s b, a declaration's own name, a JSX
// attribute
const NAMING = [
  (ts, p, n) => (ts.isPropertyAccessExpression(p) || ts.isPropertyAssignment(p)) && p.name === n,
  (ts, p, n) => (ts.isVariableDeclaration(p) || ts.isParameter(p) || ts.isFunctionDeclaration(p)) && p.name === n,
  (ts, p, n) => ts.isBindingElement(p) && (p.name === n || p.propertyName === n),
  (ts, p) => ts.isJsxAttribute(p),
];

function isRead(ts, node) {
  return ts.isIdentifier(node) && !NAMING.some((naming) => naming(ts, node.parent, node));
}

export function reads(ts, nodes, skip = []) {
  const found = new Set();
  const skipped = new Set(skip);
  const visit = (node) => {
    if (skipped.has(node)) {
      return;
    }
    if (isRead(ts, node)) {
      found.add(node.text);
    }
    ts.forEachChild(node, visit);
  };
  nodes.forEach(visit);
  return [...found];
}

export function connected(items, linked) {
  const parent = items.map((_, i) => i);
  const top = (i) => (parent[i] === i ? i : top(parent[i]));
  items.forEach((a, i) => {
    items.slice(0, i).forEach((b, j) => {
      if (linked(a, b)) {
        parent[top(i)] = top(j);
      }
    });
  });
  const groups = new Map();
  items.forEach((item, i) => groups.set(top(i), [...(groups.get(top(i)) ?? []), item]));
  return [...groups.values()];
}
