/* The Tests dashboard (index.html), its kit: escaping and the small pieces of markup every tab uses. Pure, shared
   through window.Tests with the tabs (tests-*.js); app.js draws them. */
(() => {
  const T = (window.Tests = window.Tests || {});
  const ESCAPED = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
  const TINT = { passed: "var(--green)", failed: "var(--red)" };
  const esc = v => String(v ?? "").replace(/[&<>"']/g, c => ESCAPED[c]);
  const at = line => (line ? ":" + line : "");
  const editor = (abs, line) => `vscode://file/${encodeURI(abs)}${at(line)}`;

  function color(percent) {
    if (percent >= 80) return "var(--green)";
    return percent >= 60 ? "var(--amber)" : "var(--red)";
  }

  /* the address a tab is opened on, read apart from the page: "#backlog/findings?q=x" → its tab, sub-tab and query;
     the old "#board" (the top bar and the complexity page link to it) is the Backlog tab on its Board */
  function address(hash) {
    const [path, query = ""] = String(hash ?? "").replace(/^#/, "").split("?");
    const [tab, sub = ""] = path.split("/");
    if (tab === "board") return { tab: "backlog", sub: "board", query };
    return { tab: tab || "overview", sub, query };
  }

  /* line numbers in a row folded into ranges: [3, 4, 5, 9] → [[3, 5], [9, 9]] */
  function ranges(lines) {
    return lines.reduce((out, n) => {
      const last = out[out.length - 1];
      if (last && n === last[1] + 1) last[1] = n;
      else out.push([n, n]);
      return out;
    }, []);
  }

  T.kit = {
    esc,
    address,
    editor,
    color,
    ranges,
    human: name => esc(String(name).replace(/^test_/, "").replace(/_/g, " ")),
    where: (file, abs, line) => `<a href="${editor(abs, line)}" title="Open in VS Code"><code>${esc(file)}${at(line)}</code></a>`,
    badge: (status, text) => `<span class="badge ${status}">${esc(text ?? status)}</span>`,
    pct: (a, b) => (b ? Math.round((a / b) * 1000) / 10 : 0),
    // F-41, F-73: a step's label without the template's "CRISSP: " and the tool in brackets reads as a name
    short: label => String(label ?? "").replace(/^CRISSP: /, "").replace(/\s*\([^)]*\)\s*$/, "").replace(/^./, c => c.toUpperCase()),
    plural: (n, one, many = one + "s") => `${n} ${n === 1 ? one : many}`,
    tint: status => TINT[status] || "var(--muted)",
    ring: (p, label, c) => `<div class="ring" style="--p:${p};--c:${c}" data-label="${esc(label)}"></div>`,
    stepLink: (key, inner) => `<a href="#steps?step=${encodeURIComponent(key)}" class="steplink">${inner}</a>`,
    /* what a part draws, only when there is something to show */
    only: (shown, draw) => (shown ? draw() : ""),
    md: v => esc(v).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>"),  // the backlog's **bold**, nothing else of Markdown
  };
})();
