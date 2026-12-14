// crissp (E11-F10-03): covered's TypeScript side, run by lib/refactor_covered.py: which tests import a file, the routes
// that render it and the screens it is (covered-reach.mjs says how).
//   request: {"file": "<path from the project's folder>", "function": "<name>"?}
import { reach } from "./covered-reach.mjs";
import { serve, typescript } from "./ts.mjs";

await serve((request) => reach(typescript(), request));
