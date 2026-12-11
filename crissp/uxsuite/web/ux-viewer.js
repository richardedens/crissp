/* The viewer (F-80): a screenshot or a design enlarged over the whole window, before, after or side by side, at fit,
   100%, 150% or 200% (keys 1 2 3 for the view, + − 0 for the zoom, Esc closes). The design stays in its sandbox. */
(() => {
  const ux = window.UX, { esc } = window.Look, $ = ux.$;
  const ZOOMS = ["fit", 1, 1.5, 2];
  let view = null;

  const before = (v, label) => `<figure class="pane"><figcaption>${label || ""}</figcaption><div class="scroll"><div class="marked">
          <img src="${esc(v.before.url)}" alt="${esc(v.before.title || "")}" data-z>${ux.marks(v.before)}</div></div>${ux.markList(v.before)}</figure>`;
  const after = (v, label) => `<figure class="pane"><figcaption>${label || ""}</figcaption><div class="scroll"><div class="mock" data-z><iframe sandbox="allow-scripts" src="${esc(v.after)}" title="The design"></iframe></div></div></figure>`;
  const panes = v => (v.mode === "both" ? before(v, "<b>Before</b> · now") + after(v, "<b>After</b> · the design") : (v.mode === "after" ? after : before)(v));

  function draw() {
    const v = view, modes = v.after && v.before ? [["before", "Before"], ["both", "Side by side"], ["after", "After"]] : [];
    $("#viewer-modes").innerHTML = modes.map(([m, l], i) => `<button class="ghost small" data-mode-to="${m}" aria-pressed="${m === v.mode}" title="key ${i + 1}">${l}</button>`).join("");
    document.querySelectorAll("#viewer [data-zoom]").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.zoom === String(v.zoom))));
    $("#viewer-body").className = `viewer-body ${v.mode === "both" ? "two" : "one"}`;
    $("#viewer-body").innerHTML = panes(v);
    $("#viewer-body").querySelectorAll("img[data-z]").forEach(img => (img.complete ? zoom() : img.addEventListener("load", zoom)));
    zoom();
  }

  /* fit: as large as the pane holds, never larger than the picture; the design is drawn 1440 wide */
  function zoomPicture(box, img) {
    const z = view.zoom === "fit" ? Math.min(1, (box.clientWidth - 2) / img.naturalWidth, (box.clientHeight - 2) / img.naturalHeight) : Number(view.zoom);
    img.style.width = `${img.naturalWidth * z}px`;
  }
  function zoomDesign(box, mock) {
    const z = view.zoom === "fit" ? Math.min(1, (box.clientWidth - 2) / 1440) : Number(view.zoom);
    mock.style.width = `${1440 * z}px`; mock.style.height = `${900 * z}px`;
    mock.firstElementChild.style.transform = `scale(${z})`;
  }
  function zoom() {
    if (!view) return;
    document.querySelectorAll("#viewer-body .pane").forEach(pane => {
      const box = pane.querySelector(".scroll"), img = pane.querySelector("img"), mock = pane.querySelector(".mock");
      if (img && img.naturalWidth) zoomPicture(box, img);
      if (mock) zoomDesign(box, mock);
    });
  }

  const zoomBy = by => { const at = ZOOMS.findIndex(z => String(z) === String(view.zoom)); view.zoom = ZOOMS[Math.max(0, Math.min(ZOOMS.length - 1, at + by))]; };
  const KEYS = { "+": () => zoomBy(1), "=": () => zoomBy(1), "-": () => zoomBy(-1), 0: () => { view.zoom = "fit"; } };
  function key(e) {
    if (!$("#viewer").open || e.target.closest("input, textarea, select")) return;
    const modes = [...document.querySelectorAll("#viewer [data-mode-to]")].map(b => b.dataset.modeTo);
    const mode = /^[1-3]$/.test(e.key) ? modes[e.key - 1] : null;
    if (mode) view.mode = mode;
    else if (KEYS[e.key]) KEYS[e.key]();
    else return;
    draw();
  }

  ux.viewer = {
    open(v) {
      view = { zoom: "fit", ...v };
      $("#viewer-title").textContent = v.title;
      if (!$("#viewer").open) $("#viewer").showModal();  // first open, so the panes have a width to fit the design to
      draw();
    },
    mode(m) { view.mode = m; draw(); },
    zoom(z) { view.zoom = z === "fit" ? "fit" : Number(z); draw(); },
  };
  window.addEventListener("resize", zoom);
  document.addEventListener("keydown", key);
  $("#viewer").addEventListener("close", () => { view = null; $("#viewer-body").innerHTML = ""; });
})();
