/* The Architecture page (E11-F7-04), its model: the map's modules as parts (their folders) or as modules, each in its
   layer's column (screens → components → API client → endpoints → services → domain → data, then other), and the edges
   between them: the imports, and the frontend's calls to the backend's endpoints. Pure: the map in, the graph out. */
(() => {
  const Arch = (window.Arch = window.Arch || {});
  const COLUMNS = [["Screens", ["screen"]], ["Components", ["component", "hook", "store"]], ["API client", ["api"]],
    ["Endpoints", ["route"]], ["Services", ["service"]], ["Domain", ["domain"]], ["Data", ["repository"]], ["Other", ["other"]]];
  function column(layer) {
    const found = COLUMNS.findIndex(([, layers]) => layers.includes(layer));
    return found < 0 ? COLUMNS.length - 1 : found;
  }
  const folder = id => id.split("/").slice(0, -1).join("/") || ".";
  const name = id => id.split("/").pop();

  const modules = map => [...map.backend.modules.map(m => ({ ...m, side: "backend" })), ...map.frontend.modules.map(m => ({ ...m, side: "frontend" }))];

  /* [from, to] per import and per call that reaches an endpoint (to the module that declares it) */
  function links(map) {
    const declared = Object.fromEntries(map.backend.endpoints.map(e => [e.id, e.module]));
    const calls = map.frontend.calls.filter(c => c.endpoint && declared[c.endpoint]).map(c => [c.module, declared[c.endpoint]]);
    return [...modules(map).flatMap(m => m.imports.map(to => [m.id, to])), ...calls];
  }

  const unique = pairs => [...new Map(pairs.filter(([a, b]) => a !== b).map(p => [p.join("\n"), p])).values()];

  /* the layer most of a part's modules are in */
  function mostly(members) {
    const counted = {};
    members.forEach(m => { counted[m.layer] = (counted[m.layer] || 0) + 1; });
    return Object.entries(counted).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))[0][0];
  }

  function parts(map) {
    const grouped = {};
    modules(map).forEach(m => { (grouped[folder(m.id)] ||= []).push(m); });
    const nodes = Object.entries(grouped).map(([id, members]) => ({ id, label: id, kind: "part", layer: mostly(members), column: column(mostly(members)), size: members.length }));
    return { nodes, edges: unique(links(map).map(([a, b]) => [folder(a), folder(b)])) };
  }

  function moduleGraph(map, focus) {
    const shown = modules(map).filter(m => !focus || folder(m.id) === focus);
    const ids = new Set(shown.map(m => m.id));
    const nodes = shown.map(m => ({ id: m.id, label: name(m.id), kind: "module", layer: m.layer, column: column(m.layer), size: m.functions.length }));
    return { nodes, edges: unique(links(map).filter(([a, b]) => ids.has(a) && ids.has(b))) };
  }

  Arch.model = {
    COLUMNS, column, folder, name, modules, links,
    graph: (map, view) => (view.level === "parts" ? parts(map) : moduleGraph(map, view.focus)),
    module: (map, id) => modules(map).find(m => m.id === id),
    members: (map, part) => modules(map).filter(m => folder(m.id) === part),
  };
})();
