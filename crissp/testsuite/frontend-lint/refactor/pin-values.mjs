// crissp (E11-F10-05): the values pin puts in a test, from what the real callers pass (the uses tool's facts). A
// literal goes in as it is; any other expression becomes a named placeholder that the answer flags, never a guess.
//
//   callers(uses, n)          the n callers that pass the most, most first
//   where(use)                "file:line" of a caller
//   shows(ts, text)           the text a literal string or number shows, else null
//   new Values(ts, typed)     the placeholders of one test: value(name, text, use), placeholder(name, note),
//                             declarations() (the test's const lines) and checks (what to fill in)

const LITERALS = ["StringLiteral", "NumericLiteral", "TrueKeyword", "FalseKeyword", "NullKeyword", "NoSubstitutionTemplateLiteral"];

export function callers(uses, n) {
  const passing = (use) => Object.keys(use.passes ?? {}).length;
  return [...(uses ?? [])].sort((a, b) => passing(b) - passing(a)).slice(0, n);
}

export function where(use) {
  return `${use.file}:${use.line}`;
}

function expression(ts, text) {
  const sf = ts.createSourceFile("value.ts", `(${text});`, ts.ScriptTarget.Latest, true);
  const [st] = sf.statements;
  const whole = sf.statements.length === 1 && ts.isExpressionStatement(st) && sf.parseDiagnostics.length === 0;
  return whole ? st.expression.expression : null;
}

// a value written out in full: literals, and arrays and objects of them
function written(ts, node) {
  if (LITERALS.some((name) => ts.SyntaxKind[name] === node.kind) || (ts.isIdentifier(node) && node.text === "undefined")) {
    return true;
  }
  if (ts.isPrefixUnaryExpression(node) && ts.isNumericLiteral(node.operand)) {
    return true;
  }
  if (ts.isArrayLiteralExpression(node)) {
    return node.elements.every((e) => written(ts, e));
  }
  if (ts.isObjectLiteralExpression(node)) {
    return node.properties.every((p) => ts.isPropertyAssignment(p) && written(ts, p.initializer));
  }
  return false;
}

export function literal(ts, text) {
  const node = expression(ts, text);
  return Boolean(node) && written(ts, node);
}

export function shows(ts, text) {
  const node = expression(ts, text);
  const shown = node && (ts.isStringLiteralLike(node) || ts.isNumericLiteral(node));
  return shown ? node.text : null;
}

export class Values {
  constructor(ts, typed) {
    this.ts = ts;
    this.typed = typed;
    this.lines = [];
    this.checks = [];
    this.taken = new Set();
  }

  placeholder(name, note) {
    let id = name;
    for (let n = 2; this.taken.has(id); n += 1) {
      id = `${name}${n}`;
    }
    this.taken.add(id);
    const empty = this.typed ? "undefined as never" : "undefined";
    this.lines.push(`const ${id} = ${empty}; // placeholder: ${note}`);
    this.checks.push(`fill in ${id} (${note})`);
    return id;
  }

  // what goes in for a value a caller passes: the literal, or a placeholder named after it
  value(name, text, use) {
    if (literal(this.ts, text)) {
      return text;
    }
    const said = use ? `${where(use)} passes ${text}` : "declared, no caller passes it";
    return this.placeholder(name, said);
  }

  declarations() {
    return this.lines;
  }
}
