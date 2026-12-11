/* The measured rules (E7-F2-02): what the browser itself checks on the screen at every shot, so the team does not spend
   tokens finding it in a picture. ux_shoot.py and ux_map.py add this file to the page and call
   window.crisspMeasure(checks, touch); each finding says which check, where on the screen (the viewport's CSS pixels,
   null when it is off the screen) and what it found. It only reads the page; focus is moved and given back. One
   function per check; they run in the order of CHECKS, whatever order the rules ask them in. A block, not a function:
   its names stay in it, and nothing but window.crisspMeasure reaches the product's page. */
{
  const MAX = 20;
  const CONTROLS = "a[href], button, input:not([type=hidden]), select, textarea, [role=button], [role=link], [tabindex]:not([tabindex='-1'])";
  const box = el => {
    const r = el.getBoundingClientRect();
    return { x: Math.round(r.left), y: Math.round(r.top), w: Math.round(r.width), h: Math.round(r.height) };
  };
  const onScreen = b => b.w > 0 && b.h > 0 && b.y < innerHeight && b.y + b.h > 0 && b.x < innerWidth && b.x + b.w > 0;
  const shown = el => {
    const s = getComputedStyle(el);
    return s.display !== "none" && s.visibility !== "hidden" && Number(s.opacity) > 0 && el.getClientRects().length > 0;
  };
  const label = el => (el.getAttribute("aria-label") || el.textContent || el.getAttribute("value") || el.tagName).trim().replace(/\s+/g, " ").slice(0, 60);
  const all = sel => [...document.querySelectorAll(sel)].filter(shown);

  /* text clipped by its box without an ellipsis, or a leaf that runs past the screen's right edge */
  const overflow = add => {
    for (const el of all("body *").filter(x => x.textContent.trim() && x.children.length <= 3)) {
      const s = getComputedStyle(el);
      const cut = el.scrollWidth > el.clientWidth + 2 && ["hidden", "clip"].includes(s.overflowX) && s.textOverflow !== "ellipsis";
      const past = box(el).x + box(el).w > innerWidth + 1 && el.children.length === 0;
      if (cut || past) add(el, `"${label(el)}" ${cut ? "is cut off" : "runs past the screen's edge"}`);
    }
  };
  /* on a touch screen: a control under 44 × 44, a link inside running text left alone */
  const tapTargets = (add, touch) => {
    if (!touch) return;
    const inText = el => el.tagName === "A" && getComputedStyle(el).display === "inline" && el.parentElement.closest("p, li, td");
    for (const el of all(CONTROLS).filter(x => !inText(x))) {
      const b = box(el);
      if (onScreen(b) && (b.w < 44 || b.h < 44)) add(el, `"${label(el)}" is ${b.w} × ${b.h}, under 44 × 44`);
    }
  };
  /* the primary action (by its class or a form's submit, else the largest button) below the first screen */
  const belowFold = add => {
    const buttons = all("button, a[href], input[type=submit], [role=button]");
    const primary = buttons.find(el => /primary|cta|main-action/i.test(el.className) || (el.type === "submit" && el.form))
      || buttons.map(el => [el, box(el).w * box(el).h]).sort((a, b) => b[1] - a[1]).map(x => x[0])[0];
    if (primary && box(primary).y >= innerHeight) add(primary, `"${label(primary)}" starts ${box(primary).y - innerHeight} px below the first screen`, null);
  };
  /* a dialog or menu whose surface the page shows through: no full colour, no blur, no picture */
  const alphaOf = colour => { const rgba = colour.match(/rgba?\(([^)]+)\)/); return rgba ? Number(rgba[1].split(/[,/ ]+/)[3] ?? "1") : 0; };
  const dialogOpaque = add => {
    for (const el of all("dialog[open], [role=dialog], [aria-modal=true], [role=menu]")) {
      const s = getComputedStyle(el), a = alphaOf(s.backgroundColor);
      if (a < 1 && s.backdropFilter === "none" && s.backgroundImage === "none") add(el, `a dialog's surface is ${a === 0 ? "transparent" : "see-through (" + a + ")"}`);
    }
  };
  /* the first thirty controls focused one by one: no outline and nothing else that changes is no visible focus */
  const looks = s => [s.outlineStyle, s.outlineWidth, s.boxShadow, s.borderColor, s.backgroundColor].join("|");
  const focusVisible = add => {
    const before = document.activeElement;
    for (const el of all(CONTROLS).slice(0, 30)) {
      const was = looks(getComputedStyle(el));
      el.focus({ preventScroll: true });
      if (document.activeElement !== el) continue;
      const s = getComputedStyle(el), ring = s.outlineStyle !== "none" && parseFloat(s.outlineWidth) > 0;
      if (!ring && looks(s) === was && onScreen(box(el))) add(el, `"${label(el)}" shows no focus`);
    }
    if (before && before.focus) before.focus({ preventScroll: true }); else document.activeElement?.blur();
  };

  const CHECKS = { overflow, "tap-targets": tapTargets, "below-fold": belowFold, "dialog-opaque": dialogOpaque, "focus-visible": focusVisible };
  window.crisspMeasure = function (checks, touch) {
    const out = [];
    /* what a check found: where the element is unless it says where (null: off the first screen), MAX per check */
    const adder = check => (el, detail, where) => {
      if (out.filter(f => f.check === check).length < MAX) out.push({ check, where: where === undefined ? box(el) : where, detail });
    };
    Object.entries(CHECKS).filter(([check]) => checks.includes(check)).forEach(([check, run]) => run(adder(check), touch));
    return out;
  };
}
