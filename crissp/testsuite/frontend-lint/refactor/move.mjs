// crissp (E11-F10-07): the move tool's TypeScript side, run by lib/refactor_move.py: a file moved and every import of
// it rewritten (re-exports, barrels and tsconfig paths aliases too, an alias kept an alias). It writes nothing.
//   request: {"file", "to", "check"?: type-check before and after}   answer: {edits, files, gone, worse?}
import { moved } from "./move-edits.mjs";
import { serve, typescript } from "./ts.mjs";

await serve((request) => moved(typescript(), request));
