// crissp (E11-F10-02): the score tool's TypeScript side, run by lib/refactor_score.py through lib/refactor_node.py.
// What it asks and answers: scores.mjs.
import { linter, scored } from "./scores.mjs";
import { serve, typescript } from "./ts.mjs";

await serve((request) => scored(typescript(), linter(), request));
