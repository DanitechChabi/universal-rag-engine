// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
/* Pages Connecteurs et Développeurs : menu du téléphone et dessins à la volée. */
(function () {
  "use strict";
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  var reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  var nav = $("#nav");
  function onScroll() { nav.classList.toggle("scrolled", window.scrollY > 8); }
  window.addEventListener("scroll", onScroll, { passive: true });
  onScroll();

  var burger = $(".burger"), menu = $("#menu-mobile");
  function setMenu(open) {
    burger.setAttribute("aria-expanded", String(open));
    burger.setAttribute("aria-label", document.documentElement.lang === "en" ? (open ? "Close menu" : "Open menu") : (open ? "Fermer le menu" : "Ouvrir le menu"));
    menu.hidden = !open;
  }
  burger.addEventListener("click", function () { setMenu(menu.hidden); });
  $$("a", menu).forEach(function (a) { a.addEventListener("click", function () { setMenu(false); }); });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape" && !menu.hidden) { setMenu(false); burger.focus(); } });
  window.addEventListener("resize", function () { if (window.innerWidth > 1060 && !menu.hidden) setMenu(false); });

  // Les dessins se tracent quand ils arrivent à l'écran.
  var doodles = $$(".doodle, .pg-steps");
  if (reduce || !("IntersectionObserver" in window)) {
    doodles.forEach(function (el) { el.classList.add("drawn"); });
    return;
  }
  var io = new IntersectionObserver(function (entries) {
    entries.forEach(function (e) {
      if (!e.isIntersecting) return;
      e.target.classList.add("drawn");
      io.unobserve(e.target);
    });
  }, { rootMargin: "0px 0px -12% 0px" });
  doodles.forEach(function (el) { io.observe(el); });
})();
