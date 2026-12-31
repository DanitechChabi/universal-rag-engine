/* Pages intérieures : les dessins se tracent et les blocs apparaissent quand ils arrivent à l'écran.
   L'en-tête est dans menu.js. */
(function () {
  "use strict";
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  var reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var dessins = $$(".doodle, .pg-steps, .scene"), blocs = $$(".reveal");
  $$(".scene").forEach(function (sc) { $$(".s", sc).forEach(function (p, i) { p.style.transitionDelay = (i * 0.07).toFixed(2) + "s"; }); });
  if (reduce || !("IntersectionObserver" in window)) {
    dessins.forEach(function (el) { el.classList.add("drawn", "on"); });
    blocs.forEach(function (el) { el.classList.add("in"); });
    return;
  }
  var io = new IntersectionObserver(function (entries) {
    entries.forEach(function (e) {
      if (!e.isIntersecting) return;
      e.target.classList.add("drawn", "on", "in");
      io.unobserve(e.target);
    });
  }, { rootMargin: "0px 0px -10% 0px", threshold: 0.08 });
  dessins.concat(blocs).forEach(function (el) { io.observe(el); });
})();
