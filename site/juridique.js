// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
/* Textes légaux (ADR-0137) : « L'essentiel » ne garde que les phrases simples ; « Imprimer » remet toujours le texte complet. */
(function () {
  "use strict";
  var corps = document.querySelector(".ju"), vues = document.querySelectorAll("[data-vue]");
  if (!corps) return;
  function voir(court) {
    corps.classList.toggle("ju-court", court);
    [].forEach.call(vues, function (b) { b.setAttribute("aria-pressed", String((b.getAttribute("data-vue") === "essentiel") === court)); });
  }
  [].forEach.call(vues, function (b) { b.addEventListener("click", function () { voir(b.getAttribute("data-vue") === "essentiel"); }); });
  document.querySelector("[data-imprimer]").addEventListener("click", function () { window.print(); });
  // Le texte qui engage est celui qu'on imprime, et celui qu'un lien vers un article doit montrer.
  window.addEventListener("beforeprint", function () { voir(false); });
  window.addEventListener("hashchange", function () { voir(false); });
})();
