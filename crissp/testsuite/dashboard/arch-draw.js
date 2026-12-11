/* The Architecture page (E11-F7-04), its drawing: the graph in SVG, drawn here (no library, nothing from outside), where
   arch-layout.js places it. A node per part or module, a curve per edge: forward to a later layer, dashed back
   against the layers, an arc within one layer. A node is a button: click or Enter selects it. */
(() => {
  const Arch = window.Arch, { esc } = window.Look, S = Arch.layout.SIZE;
  const LABEL = 17;

  const short = text => (text.length > LABEL ? `…${text.slice(-(LABEL - 1))}` : text);

  /* left to right: from the right side of one node to the left side of the other */
  function across(a, b) {
    const x1 = a.x + S.w, y1 = a.y + S.h / 2, y2 = b.y + S.h / 2;
    if (a.x === b.x) {
      const r = Math.min(S.gap - 4, 8 + Math.abs(y2 - y1) / 12);
      return ["same", `M${x1},${y1} C${x1 + r},${y1} ${x1 + r},${y2} ${x1},${y2}`];
    }
    if (b.x < a.x) {  // back: from its left side to the other's right side
      const x2 = b.x + S.w, bend = Math.max(30, (a.x - x2) / 3);
      return ["back", `M${a.x},${y1} C${a.x - bend},${y1} ${x2 + bend},${y2} ${x2},${y2}`];
    }
    const bend = (b.x - x1) / 2;
    return ["forward", `M${x1},${y1} C${x1 + bend},${y1} ${b.x - bend},${y2} ${b.x},${y2}`];
  }

  /* top to bottom: from the bottom of one node to the top of the other */
  function down(a, b) {
    const x1 = a.x + S.w / 2, x2 = b.x + S.w / 2, y1 = a.y + S.h, y2 = b.y;
    const mid = (y1 + y2) / 2;
    return [y2 > a.y ? "forward" : "back", `M${x1},${y1} C${x1},${mid} ${x2},${mid} ${x2},${y2}`];
  }

  function edge([from, to], places) {
    const a = places.at[from], b = places.at[to];
    if (!a || !b) return "";
    const [kind, d] = (places.vertical ? down : across)(a, b);
    return `<path class="edge ${kind}" d="${d}"></path>`;
  }

  function node(n, at, selected) {
    const p = at[n.id], what = `${n.kind} ${n.id}, ${n.layer}`;
    return `<g class="node L-${esc(n.layer)}${n.id === selected ? " sel" : ""}" data-node="${esc(n.id)}" data-kind="${n.kind}" tabindex="0" role="button" aria-label="${esc(what)}">
      <title>${esc(n.id)}</title><rect x="${p.x}" y="${p.y}" width="${S.w}" height="${S.h}" rx="7"></rect>
      <text x="${p.x + 8}" y="${p.y + 26}">${esc(short(n.label))}</text></g>`;
  }

  /* the graph in the room there is (its width in CSS pixels) */
  function svg(graph, selected, room) {
    const places = Arch.layout.fit(graph.nodes, room);
    const heads = places.heads.map(h => `<text class="col" x="${h.x}" y="${h.y}">${esc(h.label)}</text>`).join("");
    const lines = graph.edges.map(e => edge(e, places)).join("");
    const reading = [...graph.nodes].sort((a, b) => places.at[a.id].y - places.at[b.id].y || places.at[a.id].x - places.at[b.id].x);
    const what = `${graph.nodes.length} nodes in ${places.heads.length} layers, ${places.vertical ? "top to bottom" : "left to right"}`;
    return `<svg class="arch" viewBox="0 0 ${places.width} ${places.height}" width="${places.width}" height="${places.height}" role="group" aria-label="${what}">
      ${heads}<g class="edges">${lines}</g>${reading.map(n => node(n, places.at, selected)).join("")}</svg>`;
  }

  Arch.draw = { svg };
})();
