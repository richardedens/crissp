// crissp (E11-F10-06): the split tool's TypeScript side, run by lib/refactor_split.py. Nothing is written.
//   request: {"file": "<path, from the project's folder>", "name": "<function, component or hook>"}
//   answer: split-propose.mjs's {unit, groups, rest, one}
import { propose } from "./split-propose.mjs";
import { serve, typescript } from "./ts.mjs";

await serve(({ file, name }) => propose(typescript(), file, name));
