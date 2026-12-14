// crissp (E11-F10-04): every use of a component, hook or function across its project, with what each passes, and its
// own imports, hooks and API calls. Run by lib/refactor_uses.py through lib/refactor_node.py.
//   request: {"file": "<path, from the project's folder>", "name": "<unit>"}   answer: uses-facts.mjs facts()
import { serve, typescript } from "./ts.mjs";
import { facts } from "./uses-facts.mjs";

await serve(({ file, name }) => facts(typescript(), file, name));
