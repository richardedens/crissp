/* The parts more than one tab shows: the verdict buttons, the walk picker, a walk's screenshots, a persona's pointer
   at a shot, and what the browser measured on a shot (E7-F2-02, measure.js). */
(() => {
  const ux = window.UX, { esc, badge } = window.Look;

  /* Approve and Approve with a remark are the same verdict: the reason tells them apart */
  const PRESSED = {
    "approve-remark": held => held?.verdict === "approve" && !!held?.reason,
    approve: held => held?.verdict === "approve" && !held?.reason,
  };
  const pressed = (v, held) => (PRESSED[v] || (h => h?.verdict === v))(held);
  const heldBy = (id, held) => {
    const by = ux.S.held[id];
    return !held && by ? `<span class="small muted">${esc(by.verdict)}, by your verdict on ${esc(by.by.replace("/", " "))}</span>` : "";
  };
  ux.verdictButtons = (id, options) => {
    const held = ux.S.verdicts[id];
    return `<div class="verdicts">${options.map(([v, label]) => `<button class="ghost small" data-verdict="${v}" data-id="${esc(id)}" aria-pressed="${pressed(v, held)}">${label}</button>`).join("")}
      ${held?.reason ? `<span class="small muted">“${esc(held.reason)}”</span>` : ""}${heldBy(id, held)}</div>`;
  };

  ux.walkPicker = (w, to) => `<div class="toolbar"><select id="walk" data-to="${to}" aria-label="Walk">${ux.S.walks.map(x => `<option value="${esc(x.id)}" ${x === w ? "selected" : ""}>${esc(x.title)}</option>`).join("")}</select></div>`;

  const measuredBadge = s => ((s.measured || []).length ? " " + badge("must", `${s.measured.length} measured`) : "");
  const shot = (w, s) => (s.url ? `<figure><button class="shot" data-view="shot" data-walk="${esc(w.id)}" data-device="${esc(s.device)}" data-n="${s.n}" title="Enlarge"><img src="${esc(s.url)}" alt="${esc(s.title)}" loading="lazy"></button><figcaption>${esc(s.device)} ${s.n} · ${esc(s.title)}${measuredBadge(s)}</figcaption></figure>`
    : `<p class="small">${badge("failed", s.device)} ${esc(s.error)}</p>`);
  ux.shotsOf = w => `<div class="shots">${w.shots.map(s => shot(w, s)).join("") || '<p class="small muted">No screenshots yet.</p>'}</div>`;

  /* a shot a persona points at ("laptop 1") opens enlarged */
  ux.shotRef = (w, ref) => {
    const [device, n] = String(ref || "").split(" ");
    const s = (w.shots || []).find(x => x.device === device && String(x.n) === n && x.url);
    if (s) return `<button class="link small" data-view="shot" data-walk="${esc(w.id)}" data-device="${esc(device)}" data-n="${esc(n)}">${esc(ref)} ⤢</button>`;
    return ref ? `<span class="small muted">${esc(ref)}</span>` : "";
  };

  /* What the browser itself checks at every shoot for a rule. On a shot: a box on the picture where it is, and the
     list under it. The screenshot is the viewport at its CSS size, so a place is a share of the picture's size. */
  ux.MEASURES = [["overflow", "Text that overflows"], ["tap-targets", "Tap targets under 44 × 44 (phone)"],
    ["below-fold", "The primary action below the fold"], ["dialog-opaque", "See-through dialogs"], ["focus-visible", "No visible focus"]];
  ux.measureName = m => (ux.MEASURES.find(x => x[0] === m) || [m, m])[1];
  const SIZE = { laptop: [1440, 900], phone: [390, 844] };
  ux.sizeOf = device => SIZE[device] || [1440, 900];
  ux.place = (where, [W, H]) => `left:${100 * where.x / W}%;top:${100 * where.y / H}%;width:${100 * where.w / W}%;height:${100 * where.h / H}%`;
  ux.marks = s => (s.measured || []).filter(f => f.where).map((f, i) => `<span class="mark" title="${esc(ux.measureName(f.check))}: ${esc(f.detail)}" style="${ux.place(f.where, ux.sizeOf(s.device))}"><b>${i + 1}</b></span>`).join("");
  const measured = (f, n) => `<li${f.where ? ` value="${n}"` : ' class="off-screen"'}>${badge("must", ux.measureName(f.check))} ${esc(f.detail)}${f.rule ? ` <code class="muted">${esc(f.rule)}</code>` : ""}${f.where ? "" : ' <span class="muted">(not on the first screen)</span>'}</li>`;
  ux.markList = s => {
    if (!(s.measured || []).length) return "";
    let n = 0;
    return `<ol class="measured small">${s.measured.map(f => measured(f, f.where ? ++n : n)).join("")}</ol>`;
  };
})();
