// crissp (E11-F10-04): an import, re-export or declaration said in one short line, the way it reads in the code.
//   describeImport(ts, node)   import { A as B } from "./x" · import B from "./x" · import * as ns from "./x" ·
//                              export { A } from "./x" · export default A · "this file" for a declaration
const SAID = {
  ImportSpecifier: (node) => `import { ${node.getText()} } from ${node.parent.parent.parent.moduleSpecifier.getText()}`,
  ImportClause: (node) => `import ${node.name.getText()} from ${node.parent.moduleSpecifier.getText()}`,
  NamespaceImport: (node) => `import * as ${node.name.getText()} from ${node.parent.parent.moduleSpecifier.getText()}`,
  ExportSpecifier: (node) => {
    const from = node.parent.parent.moduleSpecifier;
    return `export { ${node.getText()} }${from ? ` from ${from.getText()}` : ""}`;
  },
  ExportAssignment: (node) => node.getText().replace(/;$/, ""),
};

export function describeImport(ts, node) {
  const say = node && SAID[ts.SyntaxKind[node.kind]];
  return say ? say(node) : "this file";
}
