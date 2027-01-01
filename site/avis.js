// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
/* « Cette page est-elle claire ? » (ADR-0124). La réponse part au clic, sans nom ni témoin de connexion (api/avis.js). */
(function () {
  "use strict";
  var bloc = document.querySelector(".avis");
  if (!bloc || !window.fetch) return;
  var choix = bloc.querySelector(".avis-choix"), form = bloc.querySelector("form"), zone = bloc.querySelector("textarea");
  var fin = bloc.querySelector(".avis-fin"), arrivee = Date.now(), suite, premier = Promise.resolve();
  function dire(cle) { fin.textContent = bloc.getAttribute("data-" + cle); fin.hidden = false; }
  function envoyer(clair, texte) {
    var corps = { page: location.pathname.replace(/index\.html$/, ""), clair: clair, depuis_ms: Date.now() - arrivee, site: form.elements.site.value };
    if (texte) corps.texte = texte;
    if (suite) corps.suite = suite;
    return fetch("/api/avis", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(corps) }).then(function (r) {
      if (!r.ok) throw new Error(String(r.status));
      return r.json();
    });
  }
  choix.addEventListener("click", function (e) {
    var b = e.target.closest("button");
    if (!b) return;
    var clair = b.getAttribute("data-clair") === "oui";
    choix.hidden = true;
    if (clair) { dire("merci"); envoyer(true).catch(function () { /* la page a déjà remercié : rien d'utile à ajouter */ }); return; }
    form.hidden = false;
    zone.focus();
    premier = envoyer(false).then(function (j) { suite = j.id; }).catch(function () { /* la phrase partira seule */ });
  });
  form.addEventListener("submit", function (e) {
    e.preventDefault();
    var texte = zone.value.trim();
    if (!texte) { zone.focus(); return; }
    var bouton = form.querySelector("button");
    bouton.disabled = true;
    premier.then(function () { return envoyer(false, texte); }).then(function () { form.hidden = true; dire("suite"); }, function () { bouton.disabled = false; dire("panne"); });
  });
})();
