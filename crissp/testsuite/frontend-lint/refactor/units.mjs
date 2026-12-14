// crissp (E11-F10-01): the functions, components and hooks of one file, with their lines. The smallest refactor
// script, and the proof that the path from lib/refactor_node.py to the kit's TypeScript holds.
//   request: {"file": "<path, from the project's folder>"}   answer: {"units": [{name, kind, start, end}]}
import { serve, typescript, units } from "./ts.mjs";

await serve(({ file }) => ({
  units: units(typescript(), file).map(({ name, kind, start, end }) => ({ name, kind, start, end })),
}));
