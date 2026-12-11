/* The Architecture page (E11-F7-04), where each node goes: the layers left to right, one column each, when they fit the
   width there is; on a narrow screen (a phone) the layers top to bottom instead, one lane each, its nodes in rows, so
   nothing runs past the screen. Pure: the nodes and the width in, the places out. */
(() => {
  const Arch = window.Arch;
  const SIZE = { w: 136, h: 44, gap: 16, row: 10, top: 30, lane: 30 };
  const byLabel = nodes => [...nodes].sort((a, b) => a.label.localeCompare(b.label));
  const used = nodes => [...new Set(nodes.map(n => n.column))].sort((a, b) => a - b);
  const head = (column, x, y) => ({ x, y, label: Arch.model.COLUMNS[column][0] });

  function columns(nodes) {
    const cols = used(nodes), rows = {}, at = {};
    for (const n of byLabel(nodes)) {
      const row = (rows[n.column] = (rows[n.column] ?? -1) + 1);
      at[n.id] = { x: cols.indexOf(n.column) * (SIZE.w + SIZE.gap), y: SIZE.top + row * (SIZE.h + SIZE.row) };
    }
    const deepest = Math.max(0, ...Object.values(rows)) + 1;
    const heads = cols.map((c, i) => head(c, i * (SIZE.w + SIZE.gap), 16));
    return { at, heads, vertical: false, width: cols.length * (SIZE.w + SIZE.gap), height: SIZE.top + deepest * (SIZE.h + SIZE.row) };
  }

  function lanes(nodes, room) {
    const perRow = Math.max(1, Math.floor((room + SIZE.row) / (SIZE.w + SIZE.row))), at = {}, heads = [];
    let y = 0;
    for (const c of used(nodes)) {
      heads.push(head(c, 0, y + 16));
      const mine = byLabel(nodes.filter(n => n.column === c));
      mine.forEach((n, i) => { at[n.id] = { x: (i % perRow) * (SIZE.w + SIZE.row), y: y + SIZE.lane + Math.floor(i / perRow) * (SIZE.h + SIZE.row) }; });
      y += SIZE.lane + Math.ceil(mine.length / perRow) * (SIZE.h + SIZE.row);
    }
    return { at, heads, vertical: true, width: Math.min(nodes.length, perRow) * (SIZE.w + SIZE.row), height: y };
  }

  /* the layers left to right when they fit the room, else top to bottom */
  function fit(nodes, room) {
    const wide = columns(nodes);
    return wide.width <= room ? wide : lanes(nodes, room);
  }

  Arch.layout = { SIZE, fit };
})();
