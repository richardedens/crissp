/* The Complexity page (E11-F5-01): the treemap, every file a rectangle sized by its code lines and coloured by its
   worst cyclomatic complexity, laid out squarified (Bruls, Huizing, van Wijk) so the rectangles stay near square. */
(() => {
  const Cx = window.Cx, { esc } = window.Look;
  const W = 1000, H = 420, LABEL_W = 90, LABEL_H = 18;
  const sum = row => row.reduce((a, r) => a + r.area, 0);

  /* how far from square the worst rectangle of a row along a side of this length is */
  function aspect(row, side) {
    const s = sum(row), areas = row.map(r => r.area);
    return Math.max((side * side * Math.max(...areas)) / (s * s), (s * s) / (side * side * Math.min(...areas)));
  }

  /* a row laid along the shorter side of the box; what is left of the box */
  function place(row, box, out) {
    const area = sum(row), wide = box.w >= box.h;
    const thick = area / (wide ? box.h : box.w);
    let at = wide ? box.y : box.x;
    for (const r of row) {
      const length = r.area / thick;
      out.push(wide ? { ...r, x: box.x, y: at, w: thick, h: length } : { ...r, x: at, y: box.y, w: length, h: thick });
      at += length;
    }
    return wide ? { x: box.x + thick, y: box.y, w: box.w - thick, h: box.h } : { x: box.x, y: box.y + thick, w: box.w, h: box.h - thick };
  }

  function squarify(items, box) {
    const total = items.reduce((a, i) => a + i.value, 0), out = [];
    if (!total) return out;
    let rest = box, row = [];
    for (const item of items.map(i => ({ ...i, area: (i.value / total) * box.w * box.h }))) {
      const side = Math.min(rest.w, rest.h);
      if (row.length && aspect([...row, item], side) > aspect(row, side)) {
        rest = place(row, rest, out);
        row = [];
      }
      row.push(item);
    }
    if (row.length) place(row, rest, out);
    return out;
  }

  const name = file => file.split("/").pop();
  const tile = r => `<g class="t-${Cx.data.tone(r.worst)}"><title>${esc(r.file)}: ${r.value} code lines, worst complexity ${r.worst}</title>
      <rect x="${r.x.toFixed(1)}" y="${r.y.toFixed(1)}" width="${r.w.toFixed(1)}" height="${r.h.toFixed(1)}"></rect>
      ${r.w > LABEL_W && r.h > LABEL_H ? `<text x="${(r.x + 6).toFixed(1)}" y="${(r.y + 14).toFixed(1)}">${esc(name(r.file))}</text>` : ""}</g>`;

  function treemap(files) {
    const items = files.filter(f => f.lines > 0).map(f => ({ file: f.file, value: f.lines, worst: f.worst }));
    const rects = squarify(items, { x: 0, y: 0, w: W, h: H });
    return `<section class="card" aria-label="Treemap"><h3>Files by size and worst score</h3>
      <p class="muted small">Sized by code lines, coloured by the worst cyclomatic complexity: green up to 10, teal to 15, amber to 29, orange to 49, red above. Hover a file for its name and scores.</p>
      <svg class="treemap" viewBox="0 0 ${W} ${H}" role="img" aria-label="${Cx.data.plural(rects.length, "file")} by size and worst score">${rects.map(tile).join("")}</svg></section>`;
  }

  Cx.treemap = { squarify, treemap };
})();
