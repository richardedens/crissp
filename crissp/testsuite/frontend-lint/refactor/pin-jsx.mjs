// crissp (E11-F10-05): what a component shows, as Testing Library finds it (by role, label and text, never by test id
// or class), and which of its elements call a handler prop.
//
//   shown(ts, fn, known)   {queries, handlers, dynamic}: queries: the query texts of what it shows ('getByRole("button",
//                          { name: "Save" })'); handlers: [{prop, event, query}] (query null when no element is found
//                          by one); dynamic: the shown expressions no caller's literal gives a value (not asserted).
//                          known: {prop: the text its literal shows}

const ROLES = { button: "button", a: "link", h1: "heading", h2: "heading", h3: "heading", h4: "heading", h5: "heading", h6: "heading" };
const FIELDS = new Set(["input", "select", "textarea"]);
const EVENTS = new Set(["onClick", "onDoubleClick", "onChange", "onInput", "onSubmit", "onBlur", "onFocus", "onKeyDown"]);
const quote = JSON.stringify;
const LOGICAL = ["AmpersandAmpersandToken", "BarBarToken", "QuestionQuestionToken"];

function tagOf(ts, node) {
  const opening = ts.isJsxElement(node) ? node.openingElement : node;
  return { opening, tag: opening.tagName.getText() };
}

function attribute(ts, opening, name) {
  return opening.attributes.properties.find((a) => ts.isJsxAttribute(a) && a.name.getText() === name);
}

function attributeText(ts, opening, name) {
  const found = attribute(ts, opening, name);
  return found?.initializer && ts.isStringLiteral(found.initializer) ? found.initializer.text : null;
}

// the prop an expression names: label, or props.label
function propName(ts, node) {
  if (ts.isIdentifier(node)) {
    return node.text;
  }
  return ts.isPropertyAccessExpression(node) && ts.isIdentifier(node.expression) ? node.name.text : null;
}

// an element's own text, with the props it shows filled in from the callers' literals; null where one is not known
function ownText(ts, node, { known, dynamic }) {
  if (!ts.isJsxElement(node) || node.children.some((c) => ts.isJsxElement(c) || ts.isJsxSelfClosingElement(c))) {
    return null;
  }
  let text = "";
  for (const child of node.children) {
    const value = ts.isJsxText(child) ? child.text : known[child.expression && propName(ts, child.expression)];
    if (value === undefined) {
      dynamic.push(child.getText());
      return null;
    }
    text += value;
  }
  return text.replace(/\s+/g, " ").trim() || null;
}

function labelText(ts, node) {
  for (let at = node.parent; at; at = at.parent) {
    if (ts.isJsxElement(at) && at.openingElement.tagName.getText() === "label") {
      return at.children.filter((c) => ts.isJsxText(c)).map((c) => c.text).join(" ").replace(/\s+/g, " ").trim() || null;
    }
  }
  return null;
}

// how Testing Library finds this element, best query first: role and name, label, placeholder, text
function queryOf(ts, node, seen) {
  const { opening, tag } = tagOf(ts, node);
  const label = attributeText(ts, opening, "aria-label") ?? (FIELDS.has(tag) ? labelText(ts, node) : null);
  if (label) {
    return `getByLabelText(${quote(label)})`;
  }
  const placeholder = attributeText(ts, opening, "placeholder");
  if (placeholder) {
    return `getByPlaceholderText(${quote(placeholder)})`;
  }
  const text = ownText(ts, node, seen);
  if (!text || tag === "label") {
    return null;
  }
  return ROLES[tag] ? `getByRole(${quote(ROLES[tag])}, { name: ${quote(text)} })` : `getByText(${quote(text)})`;
}

// the handler props an event attribute calls: onClick={onSave} or onClick={() => onSave(x)}
function called(ts, attr, handlers) {
  const names = [];
  const visit = (node) => {
    const name = propName(ts, node);
    if (name && handlers.has(name)) {
      names.push(name);
    }
    ts.forEachChild(node, visit);
  };
  if (attr.initializer) {
    visit(attr.initializer);
  }
  return names;
}

function wired(ts, opening, query, handlers) {
  const events = opening.attributes.properties.filter((a) => ts.isJsxAttribute(a) && EVENTS.has(a.name.getText()));
  return events.flatMap((a) => called(ts, a, handlers).map((prop) => ({ prop, event: a.name.getText(), query })));
}

// shown only sometimes: under a condition, or in a list's callback
function sometimes(ts, node, fn) {
  for (let at = node.parent; at && at !== fn; at = at.parent) {
    const logical = ts.isBinaryExpression(at) && LOGICAL.some((name) => ts.SyntaxKind[name] === at.operatorToken.kind);
    if (logical || ts.isConditionalExpression(at) || ts.isArrowFunction(at) || ts.isFunctionExpression(at)) {
      return true;
    }
  }
  return false;
}

// seen: {fn, known, dynamic}: the component, the props' shown values, and what is not asserted so far
function findBy(ts, node, seen) {
  if (sometimes(ts, node, seen.fn)) {
    seen.dynamic.push(`<${tagOf(ts, node).tag}> (shown only sometimes)`);
    return null;
  }
  return queryOf(ts, node, seen);
}

export function shown(ts, fn, known, handlers) {
  const found = { queries: [], handlers: [], dynamic: [] };
  const visit = (node) => {
    if (ts.isJsxElement(node) || ts.isJsxSelfClosingElement(node)) {
      const query = findBy(ts, node, { fn, known, dynamic: found.dynamic });
      if (query && !found.queries.includes(query)) {
        found.queries.push(query);
      }
      found.handlers.push(...wired(ts, tagOf(ts, node).opening, query, handlers));
    }
    ts.forEachChild(node, visit);
  };
  ts.forEachChild(fn, visit);
  return found;
}
