// crissp (E11-F10-07): the extract tool's TypeScript side, run by lib/refactor_move.py: a top-level function,
// component, hook or type moved into a new or existing file, with its imports. It writes nothing.
//   request: {"file", "name", "to", "check"?: type-check before and after}   answer: {edits, files, gone, worse?}
import { extracted } from "./extract-edits.mjs";
import { serve, typescript } from "./ts.mjs";

await serve((request) => extracted(typescript(), request));
