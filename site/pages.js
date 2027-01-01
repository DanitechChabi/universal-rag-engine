// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
/* Pages intérieures : les dessins se tracent et les blocs apparaissent quand ils arrivent à l'écran ; la fiche d'une page
   s'envoie en fichier (ADR-0127). L'en-tête est dans menu.js. */
(function () {
  "use strict";
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };

  $$("[data-fiche]").forEach(function (b) {
    var pdf = function (contenu) { return new File([contenu], b.getAttribute("data-fiche").split("/").pop(), { type: "application/pdf" }); };
    if (!navigator.canShare || !window.File || !navigator.canShare({ files: [pdf("")] })) return;
    b.hidden = false;
    var pret = null;
    b.addEventListener("click", function () {
      (pret ? Promise.resolve(pret) : fetch(b.getAttribute("data-fiche")).then(function (r) { if (!r.ok) throw new Error(r.status); return r.blob(); }).then(pdf)).then(function (f) {
        pret = f;
        return navigator.share({ files: [f] });
      }).catch(function (e) {
        if (e.name === "AbortError") return; // la personne a refermé le partage
        // Réseau lent : le navigateur redemande un geste une fois le fichier reçu. Sinon, le PDF s'ouvre.
        if (pret && e.name === "NotAllowedError") b.textContent = b.getAttribute("data-pret");
        else location.href = b.getAttribute("data-fiche");
      });
    });
  });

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
