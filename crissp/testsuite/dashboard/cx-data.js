/* The Complexity page (E11-F5-01), its data: the filters per part and language, the tone of a score and the limits the
   candidates are held to. Pure: what complexity.json says in, what the page shows out. Shared through window.Cx. */
(() => {
  const Cx = (window.Cx = window.Cx || {});
  const LIMITS = [["ccn", "CCN"], ["cognitive", "Cognitive"], ["nloc", "Length"], ["nesting", "Nesting"], ["params", "Params"]];
  const TONES = [[10, "a"], [15, "b"], [29, "c"], [49, "d"], [Infinity, "e"]];
  const SIDES = ["backend", "frontend", "other"];

  const inPart = (item, part) => !part || item.part === part || item.file.startsWith(`${part}/`);
  const inLanguage = (item, language) => !language || item.language === language;
  const unique = values => [...new Set(values)].sort();
  const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;

  Cx.data = {
    LIMITS,
    plural,
    /* the items (candidates or files) in the part (a side or a folder) and language the filters name */
    filtered: (items, f) => items.filter(item => inPart(item, f.part) && inLanguage(item, f.language)),
    /* the parts to filter by: the sides that hold code, then every folder */
    parts: s => [...SIDES.filter(side => s.files.some(f => f.part === side)), ...unique(s.parts.filter(p => p.kind === "folder").map(p => p.name))],
    languages: s => unique(s.files.map(f => f.language)),
    tone: score => TONES.find(([top]) => score <= top)[1],
    over: (c, key) => c.over.includes(key),
    where: c => `${c.file}:${c.line}`,
  };
})();
