// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Avant le premier affichage (ADR-0112) : le thème choisi, l'ouverture déjà vue ou non, et une issue si le code n'arrive pas.
(function () {
  "use strict";
  var root = document.documentElement, theme = null, seen = null, tries = 2;
  try {
    theme = localStorage.getItem("urag.theme");
    seen = sessionStorage.getItem("ragoria-intro");
    tries = Number(sessionStorage.getItem("ragoria-essais")) || 0;
  } catch (e) {
    /* stockage interdit par le navigateur : thème du système, ouverture normale */
  }
  var forced = theme === "light" || theme === "dark";
  if (forced) root.setAttribute("data-theme", theme);
  var dark = forced ? theme === "dark" : matchMedia("(prefers-color-scheme: dark)").matches;
  document.querySelector('meta[name="theme-color"]').setAttribute("content", dark ? "#0b0b0c" : "#ffffff");
  // Fenêtre Windows, ou essai suivant : le nom vient d'être encré, il reste en place. Page rechargée : rien à rejouer.
  if (window.isTauri || tries > 0) root.setAttribute("data-ouverture", "suite");
  else if (seen === "1") root.setAttribute("data-ouverture", "vue");
  // Le code ou le style est refusé (réseau coupé, contrôle passager de l'hébergeur) : la page se recharge seule, deux
  // fois au plus, puis le dit et laisse la main.
  addEventListener("error", function (e) {
    var t = e.target, state = root.getAttribute("data-ouverture");
    if (!t || !(t.tagName === "SCRIPT" || (t.tagName === "LINK" && t.rel === "stylesheet"))) return;
    if (state === "reprise" || state === "panne") return;
    if (document.readyState !== "loading" && !document.getElementById("ouverture")) return;
    if (tries >= 2) return root.setAttribute("data-ouverture", "panne");
    try {
      sessionStorage.setItem("ragoria-essais", String(tries + 1));
    } catch (x) {
      return root.setAttribute("data-ouverture", "panne");
    }
    root.setAttribute("data-ouverture", "reprise");
    setTimeout(function () { location.reload(); }, 1500);
  }, true);
})();
