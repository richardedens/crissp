/* The Tests dashboard's clicks, one handler per kind: a journey's language, a screenshot in the lightbox (Escape or a
   click closes it), a test named as proof, a Backlog sub-tab, a tile or row that goes to its tab. The journey shots follow the theme
   (the shared look's crissp/look/look.js: dark by default, light remembered). */
(() => {
  const T = window.Tests;
  if (!T.run) return;
  const { human } = T.kit;
  const root = document.documentElement, $ = (sel, el = document) => el.querySelector(sel);
  const light = () => root.dataset.theme === "light";

  window.addEventListener("themechange", () => {
    document.querySelectorAll(".jshot[data-light]").forEach(i => { i.src = light() ? i.dataset.light : i.dataset.dark; });
  });

  function language(button) {
    const card = button.closest(".journey");
    card.querySelectorAll("[data-jlang]").forEach(b => b.classList.toggle("on", b === button));
    card.querySelectorAll(".jsteps").forEach(d => { d.hidden = d.dataset.lang !== button.dataset.jlang; });
  }

  function show(src, caption) {
    const box = $("#lightbox");
    $("img", box).src = src;
    $("p", box).textContent = caption;
    box.hidden = false;
  }
  const close = () => { $("#lightbox").hidden = true; };

  /* a proof names a unit test (or its module), or an E2E test: e2e:<name> */
  function proof(link, e) {
    e.preventDefault();
    const ref = link.dataset.test;
    if (ref.startsWith("e2e:")) T.go("e2e");
    else T.go("tests", "ref=" + encodeURIComponent(ref));
  }

  /* a tile or a row goes to its tab, unless the click was on a link inside it */
  function tile(el, e) {
    if (!e.target.closest("a")) T.go(el.dataset.go, el.dataset.q || "");
  }

  const CLICKS = [
    ["[data-jlang]", language],
    [".jshot[data-full-light]", shot => show(light() ? shot.dataset.fullLight : shot.dataset.fullDark, shot.alt)],
    ["[data-shot]", shot => show(shot.src, human(shot.dataset.shot.replace(/\.png$/, "")).replace(/&amp;/g, "&"))],
    ["#lightbox", close],
    ["[data-test]", proof],
    ["[data-sub]", sub => T.backlog.choose(sub.dataset.sub)],
    ["[data-go]", tile],
  ];

  document.addEventListener("click", e => {
    const found = CLICKS.map(([sel, act]) => [e.target.closest(sel), act]).find(([el]) => el);
    if (found) found[1](found[0], e);
  });
  document.addEventListener("keydown", e => { if (e.key === "Escape") close(); });
})();
