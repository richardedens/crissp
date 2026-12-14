// crissp (E11-F10-05): pin's TypeScript side, run by lib/refactor_pin.py through lib/refactor_node.py. It proposes a
// characterization test of one function, component or hook, from how its real callers use it, and writes nothing.
//   request: {"file": "<path, from the project's folder>", "name": "<its name>", "uses": [the uses tool's callers] or null}
//   answer:  {"path": where the test goes, "code": the test, "check": [what to check]}
import { propose } from "./pin-propose.mjs";
import { serve, typescript } from "./ts.mjs";

await serve((request) => propose(typescript(), request));
