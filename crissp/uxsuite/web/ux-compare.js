/* Before | After: what people see today (the walk's own screenshot, laptop or phone) next to the design, the same
   size, so a verdict is a look and a click. The mockup is drawn at the laptop size and scaled to fit (ux.fit). And what
   was built (E7-F5-01): once the walk is shot again after the approval, its new screens sit next to the design; accept
   moves the PBI to review, not good sends it back to doing with the reason as a finding. */
(() => {
  const ux = window.UX, { esc, badge } = window.Look;

  const enlarge = (w, p, d, mode) => `data-view="design" data-walk="${esc(w.id)}" data-key="${esc(p.key)}" data-device="${esc(d || "")}" data-mode="${mode}"`;
  const devicePick = (devices, d) => (devices.length > 1 ? `<span class="seg">${devices.map(x => `<button class="ghost small" data-device="${x}" aria-pressed="${x === d}">${x === "laptop" ? "Laptop" : "Phone"}</button>`).join("")}</span>` : "");
  const beforeShot = (w, p, d, before) => (before ? `<button class="shot" data-view="design" data-walk="${esc(w.id)}" data-key="${esc(p.key)}" data-device="${esc(d)}" data-mode="before" title="Enlarge"><img src="${esc(before.url)}" alt="Before: ${esc(before.title || "")}"></button>`
    : '<p class="small muted">No screenshot of this walk yet: crissp ux --shoot ' + esc(w.id) + '</p>');

  ux.compare = (w, p, now = "Before") => {
    const shot = d => (w.shots || []).find(s => s.device === d && s.url);
    const devices = ["laptop", "phone"].filter(shot);
    const d = devices.includes(ux.query.get("device")) ? ux.query.get("device") : devices[0];
    const before = d ? shot(d) : null;
    return `<div class="compare">
        <figure class="pane"><figcaption><b>${now}</b> · what people see now ${devicePick(devices, d)}</figcaption>
          <div class="frame ${d === "phone" ? "tall" : ""}">${beforeShot(w, p, d, before)}</div></figure>
        <figure class="pane"><figcaption><b>After</b> · design ${p.version}</figcaption>
          <div class="frame fit"><iframe sandbox="allow-scripts" src="${esc(p.mockup)}" title="After: design ${p.version}" tabindex="-1"></iframe>
            <button class="cover" ${enlarge(w, p, d, "after")} aria-label="Enlarge the design"></button></div></figure>
      </div>
      <div class="toolbar enlarge"><button class="primary" ${enlarge(w, p, d, "both")}>Enlarge: before and after ⤢</button>
        <button class="ghost" ${enlarge(w, p, d, "after")}>The design alone</button>
        <a class="small" href="${esc(p.mockup)}" target="_blank" rel="noopener">open in a new tab ↗</a>
      </div>`;
  };

  ux.rebuilt = (w, p) => p.verdict?.verdict === "approve" && !!w.shot_at && w.shot_at > p.verdict.at;
  const accepted = b => b.verdict === "accept";
  const said = b => (b ? badge(accepted(b) ? "passed" : "failed", accepted(b) ? "accepted" : "sent back") + (b.reason ? ` <span class="small muted">${esc(b.reason)}</span>` : "") : "");
  ux.builtOf = (w, p) => {
    const pbi = p.pbi ? esc(p.pbi) : "";
    if (!ux.rebuilt(w, p)) return `<div class="built card"><div class="label">What was built ${said(p.built)}</div><p class="small muted">Once ${pbi || "it"} is built, shoot the walk again (<code>crissp ux --shoot ${esc(w.id)}</code>): the new screens show here next to this design, to accept or send back.</p></div>`;
    return `<div class="built card"><div class="label">What was built · shot ${esc(ux.minute(w.shot_at))} ${said(p.built)}</div>
      ${ux.compare(w, p, "Built")}
      <div class="decide">${ux.verdictButtons(p.key + "/built", [["accept", "Accept"], ["send-back", "Not good…"]])}<span class="small muted">Accept moves ${pbi || "the backlog item"} to review; Not good sends it back with your reason.</span></div></div>`;
  };

  /* scale every mockup (drawn 1440 wide) to the width of its pane */
  ux.fit = () => {
    document.querySelectorAll(".frame.fit").forEach(f => {
      const i = f.querySelector("iframe");
      if (i) i.style.transform = `scale(${f.clientWidth / 1440})`;
    });
  };
  window.addEventListener("resize", ux.fit);
})();
