// crissp (E11-F10-05): the characterization test of a React component: rendered with the props its real caller
// passes, what it shows asserted by role, label and text, a mock for each handler prop, and when it is called.
//
//   componentTest(plan)   {body, checks}: the test's describe block and what to check about it
//                         plan: {ts, shape, ctx: {imports, values, test (runner()), userEvent, jestDom}, use}
import { shown } from "./pin-jsx.mjs";
import { shows } from "./pin-values.mjs";

// how an event is fired: with user-event where the project has it, else fireEvent
const FIRE = {
  onClick: ["click", "click"],
  onDoubleClick: ["dblClick", "doubleClick"],
  onChange: ["type", "change"],
  onInput: ["type", "input"],
  onSubmit: [null, "submit"],
  onBlur: [null, "blur"],
  onFocus: [null, "focus"],
  onKeyDown: [null, "keyDown"],
};
const TYPED = new Set(["type"]);
const FIRED = { change: ', { target: { value: "x" } }', input: ', { target: { value: "x" } }', keyDown: ', { key: "Enter" }' };

function fire(event, query, ctx) {
  const [user, fired] = FIRE[event];
  const target = `screen.${query}`;
  if (ctx.userEvent && user) {
    ctx.imports.add("@testing-library/user-event", "userEvent");
    return `await userEvent.${user}(${target}${TYPED.has(user) ? ', "x"' : ""});`;
  }
  ctx.imports.add("@testing-library/react", "fireEvent");
  return `fireEvent.${fired}(${target}${FIRED[fired] ?? ""});`;
}

const IDENTIFIER = /^[A-Za-z_$][\w$]*$/;

function declaredProp(name, declared) {
  return declared.get(name) ?? { name, optional: true, handler: /^on[A-Z]/.test(name) };
}

// a handler gets its mock (named after it); any other prop the caller's literal, or a placeholder
function propValue(prop, use, values) {
  const passes = use?.passes ?? {};
  const passed = prop.name in passes;
  const value = prop.handler ? prop.name : values.value(prop.name, passes[prop.name] ?? "", passed ? use : null);
  return { name: prop.name, handler: prop.handler, value, text: passed ? passes[prop.name] : null };
}

// the props the test passes: what the caller passes, and what is required
function propsOf(shape, use, values) {
  const passes = use?.passes ?? {};
  const declared = new Map(shape.params.map((p) => [p.name, p]));
  const names = [...new Set([...declared.keys(), ...Object.keys(passes)])].filter((n) => IDENTIFIER.test(n));
  return names
    .map((name) => declaredProp(name, declared))
    .filter((prop) => prop.name in passes || !prop.optional)
    .map((prop) => propValue(prop, use, values));
}

function attribute({ name, value }) {
  return /^"[^"\\]*"$/.test(value) ? `${name}=${value}` : `${name}={${value}}`;
}

function renderer(shape, props, ctx, wrapped) {
  const mocks = props.filter((p) => p.handler).map((p) => p.name);
  const element = `<${shape.name}${props.map((p) => ` ${attribute(p)}`).join("")} />`;
  ctx.imports.add("@testing-library/react", "render");
  return [
    `function render${shape.name}() {`,
    ...mocks.map((m) => `  const ${m} = ${ctx.test.fn()};`),
    `  const view = render(${element}${wrapped ? ", { wrapper: Wrapper }" : ""});`,
    `  return { ...view${mocks.map((m) => `, ${m}`).join("")} };`,
    "}",
  ];
}

function present(query, ctx) {
  return `    expect(screen.${query}).${ctx.jestDom ? "toBeInTheDocument()" : "toBeTruthy()"};`;
}

function showsNow(shape, seen, idle, ctx) {
  const taken = [...(seen.queries.length ? [] : ["asFragment"]), ...idle];
  const asserted = seen.queries.length ? seen.queries.map((q) => present(q, ctx)) : ["    expect(asFragment()).toMatchSnapshot();"];
  return [
    '  it("shows what it shows now", () => {',
    `    ${taken.length ? `const { ${taken.join(", ")} } = ` : ""}render${shape.name}();`,
    ...asserted,
    ...idle.map((h) => `    expect(${h}).not.toHaveBeenCalled();`),
    "  });",
  ];
}

function calls(shape, wired, ctx) {
  return wired.map(({ prop, event, query }) => {
    const step = fire(event, query, ctx);
    return [
      "",
      `  it("calls ${prop} on ${event.slice(2).toLowerCase()}", ${step.startsWith("await") ? "async " : ""}() => {`,
      `    const { ${prop} } = render${shape.name}();`,
      `    ${step}`,
      `    expect(${prop}).toHaveBeenCalled();`,
      "  });",
    ];
  });
}

export function componentTest({ ts, shape, ctx, use, wrapped }) {
  const props = propsOf(shape, use, ctx.values);
  const known = Object.fromEntries(props.filter((p) => p.text !== null).map((p) => [p.name, shows(ts, p.text)]).filter(([, v]) => v !== null));
  const mocks = new Set(props.filter((p) => p.handler).map((p) => p.name));
  const seen = shown(ts, shape.node, known, mocks);
  const wired = seen.handlers.filter((h) => h.query);
  const idle = [...mocks].filter((m) => !wired.some((h) => h.prop === m));
  ctx.imports.add("@testing-library/react", "screen");
  ctx.test.use("describe", "expect", "it");
  const body = [
    ...renderer(shape, props, ctx, wrapped),
    "",
    `describe(${JSON.stringify(shape.name)}, () => {`,
    ...showsNow(shape, seen, idle, ctx),
    ...calls(shape, wired, ctx).flat(),
    "});",
  ];
  const checks = [
    ...(seen.dynamic.length ? [`not asserted: ${seen.dynamic.join(", ")}`] : []),
    ...(seen.queries.length ? [] : ["nothing found by role, label or text: a snapshot of what it renders"]),
    ...idle.map((h) => `${h}: no element found by role, label or text calls it`),
  ];
  return { body, checks };
}
