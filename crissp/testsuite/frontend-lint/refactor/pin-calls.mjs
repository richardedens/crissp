// crissp (E11-F10-05): the characterization test of a function or a hook: called as each real caller calls it (a hook
// through renderHook), its current result held as a snapshot, since what it returns is not inferred.
//
//   callsTest(plan)   {body, checks}: the test's describe block and what to check about it
//                     plan: {shape, ctx: {imports, values, test (runner())}, chosen (the callers), wrapped}
import { where } from "./pin-values.mjs";

// the arguments a caller passes, by parameter name (or position); an optional one left out is left out
function argsOf(shape, use, values) {
  const passes = use?.passes ?? {};
  const args = shape.params.map((p, i) => {
    const text = passes[p.name] ?? passes[String(i)];
    if (text === undefined) {
      return p.optional ? null : values.value(p.name, "", null);
    }
    return values.value(p.name, text, use);
  });
  while (args.length && args.at(-1) === null) {
    args.pop();
  }
  return args.map((a) => a ?? "undefined").join(", ");
}

function hookCase(shape, args, wrapped) {
  return [
    `    const { result } = renderHook(() => ${shape.name}(${args})${wrapped ? ", { wrapper: Wrapper }" : ""});`,
    "    expect(result.current).toMatchSnapshot();",
  ];
}

function functionCase(shape, args) {
  const call = `${shape.name}(${args})`;
  return [shape.async ? `    await expect(${call}).resolves.toMatchSnapshot();` : `    expect(${call}).toMatchSnapshot();`];
}

export function callsTest({ shape, ctx, chosen, wrapped }) {
  const hook = shape.kind === "hook";
  if (hook) {
    ctx.imports.add("@testing-library/react", "renderHook");
  }
  ctx.test.use("describe", "expect", "it");
  const cases = (chosen.length ? chosen : [null]).map((use) => {
    const args = argsOf(shape, use, ctx.values);
    const title = use ? `as ${where(use)} calls it` : "as declared";
    const lines = hook ? hookCase(shape, args, wrapped) : functionCase(shape, args);
    const asynchronous = !hook && shape.async ? "async " : "";
    return [`  it(${JSON.stringify(title)}, ${asynchronous}() => {`, ...lines, "  });"];
  });
  const body = [`describe(${JSON.stringify(shape.name)}, () => {`, ...cases.flatMap((c, i) => (i ? ["", ...c] : c)), "});"];
  return { body, checks: ["the first run writes the snapshot: read it, it is what the code does now"] };
}
