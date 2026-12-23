// Avant le premier affichage (ADR-0112) : le thème choisi, et l'ouverture déjà vue ou non.
(function () {
  "use strict";
  var root = document.documentElement, theme = null, seen = null;
  try {
    theme = localStorage.getItem("urag.theme");
    seen = sessionStorage.getItem("ragoria-intro");
  } catch (e) {
    /* stockage interdit par le navigateur : thème du système, ouverture normale */
  }
  var forced = theme === "light" || theme === "dark";
  if (forced) root.setAttribute("data-theme", theme);
  var dark = forced ? theme === "dark" : matchMedia("(prefers-color-scheme: dark)").matches;
  document.querySelector('meta[name="theme-color"]').setAttribute("content", dark ? "#0b0b0c" : "#ffffff");
  // Fenêtre Windows : l'écran de démarrage vient d'encrer le nom, il reste en place. Page rechargée : rien à rejouer.
  if (window.isTauri) root.setAttribute("data-ouverture", "suite");
  else if (seen === "1") root.setAttribute("data-ouverture", "vue");
})();
