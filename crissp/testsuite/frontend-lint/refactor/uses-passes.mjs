// crissp (E11-F10-04): what one use passes, and what the unit declares.
//   passed(ts, checker, at, fn)   {how: "jsx" | "call" | "reference", passes: {prop or parameter: its source text},
//                                 given: the names it reaches, a spread's too}
//   declared(ts, checker, fn, kind)  a component's props (its first parameter's type), else its parameters' names
export const CLIP = 60;

export function clip(text, most = CLIP) {
  const flat = text.replace(/\s+/g, " ").trim();
  return flat.length > most ? `${flat.slice(0, most - 1)}…` : flat;
}

function parameterName(ts, parameter, index) {
  return parameter && ts.isIdentifier(parameter.name) ? parameter.name.text : `#${index + 1}`;
}

function attributeValue(ts, attribute) {
  const value = attribute.initializer;
  if (!value) {
    return "true";
  }
  return clip(ts.isJsxExpression(value) ? (value.expression?.getText() ?? "") : value.getText());
}

function attributes(ts, checker, opening) {
  const passes = {};
  const given = [];
  for (const attribute of opening.attributes.properties) {
    if (ts.isJsxSpreadAttribute(attribute)) {
      passes[`...${clip(attribute.expression.getText())}`] = "(spread)";
      given.push(...checker.getTypeAtLocation(attribute.expression).getProperties().map((p) => p.name));
      continue;
    }
    const name = attribute.name.getText();
    passes[name] = attributeValue(ts, attribute);
    given.push(name);
  }
  return { passes, given };
}

function jsx(ts, checker, opening) {
  const found = attributes(ts, checker, opening);
  const element = opening.parent;
  const inside = ts.isJsxElement(element) ? clip(element.children.map((c) => c.getText()).join("")) : "";
  if (inside) {
    found.passes.children = inside;
    found.given.push("children");
  }
  return { how: "jsx", ...found };
}

function call(ts, expression, fn) {
  const passes = {};
  const given = [];
  expression.arguments.forEach((argument, index) => {
    if (ts.isSpreadElement(argument)) {
      passes[`...${clip(argument.expression.getText())}`] = "(spread)";
      given.push(...fn.parameters.slice(index).map((p, i) => parameterName(ts, p, index + i)));
      return;
    }
    const name = parameterName(ts, fn.parameters[index], index);
    passes[name] = clip(argument.getText());
    given.push(name);
  });
  return { how: "call", passes, given };
}

function isTag(ts, parent, at) {
  return (ts.isJsxOpeningElement(parent) || ts.isJsxSelfClosingElement(parent)) && parent.tagName === at;
}

export function passed(ts, checker, at, fn) {
  const parent = at.parent;
  if (isTag(ts, parent, at)) {
    return jsx(ts, checker, parent);
  }
  if (ts.isCallExpression(parent) && parent.expression === at) {
    return call(ts, parent, fn);
  }
  return { how: "reference", passes: {}, given: [] };
}

export function declared(ts, checker, fn, kind) {
  if (kind !== "component") {
    return fn.parameters.map((p, i) => parameterName(ts, p, i));
  }
  const first = fn.parameters[0];
  return first ? checker.getTypeAtLocation(first).getProperties().map((p) => p.name) : [];
}
