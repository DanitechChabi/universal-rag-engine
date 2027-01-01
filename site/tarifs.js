// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
/* La page « Tarifs » (ADR-0138) : le prix se calcule ici, et nulle part ailleurs ; rien n'est envoyé. La boutique donne le prix du jour
   et dit si l'achat en ligne est ouvert ; sans elle, le prix écrit dans la page et le devis suffisent. */
(function () {
  "use strict";
  var c = document.getElementById("calcul");
  if (!c) return;
  var EN = document.documentElement.lang === "en", D = c.dataset, n = 4, mois = 12, prix = Number(D.prix), MAX = 1000;
  function $(s) { return c.querySelector(s); }
  function argent(x) { return EN ? "FCFA " + x.toLocaleString("en-GB") : x.toLocaleString("fr-FR").replace(/\s/g, "\u202f") + "\u00a0FCFA"; }
  function jour(d) { var t = d.toLocaleDateString(EN ? "en-GB" : "fr-FR", { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" }); return EN ? t : t.replace(/^1 /, "1er "); }
  /** Le jour du Bénin, et le même calcul que la boutique : début + n mois, moins un jour. */
  function aujourdhui() { return new Date(new Date(Date.now() + 36e5).toISOString().slice(0, 10) + "T00:00:00Z"); }
  function fin(debut, m) {
    var j = debut.getUTCDate(), d = new Date(debut);
    d.setUTCDate(1); d.setUTCMonth(d.getUTCMonth() + m);
    var dernier = new Date(Date.UTC(d.getUTCFullYear(), d.getUTCMonth() + 1, 0)).getUTCDate();
    d.setUTCDate(Math.min(j, dernier)); d.setUTCDate(d.getUTCDate() - 1);
    return d;
  }
  /** De 1 en 1 jusqu'à 10, puis de 5 en 5, de 25 en 25 : mille personnes se choisissent sans y passer la journée. */
  function suivant(sens) { var p = sens > 0 ? (n < 10 ? 1 : n < 50 ? 5 : n < 200 ? 25 : 100) : (n <= 10 ? 1 : n <= 50 ? 5 : n <= 200 ? 25 : 100); return Math.max(1, Math.min(MAX, n + sens * p)); }

  var total = prix * n * mois, compteur = 0;
  /** Le montant glisse vers sa nouvelle valeur : on voit qu'il a changé, et dans quel sens. */
  function glisser(vers) {
    var de = total, t0 = performance.now(), moi = ++compteur, z = [$("[data-total]"), $("[data-montant]")];
    total = vers;
    function poser(x) { z.forEach(function (e) { e.textContent = argent(x); }); }
    if (de === vers || matchMedia("(prefers-reduced-motion: reduce)").matches) { poser(vers); return; }
    (function pas(t) {
      if (moi !== compteur) return;
      var k = Math.min(1, (t - t0) / 380), e = 1 - Math.pow(1 - k, 3);
      poser(k === 1 ? vers : Math.round((de + (vers - de) * e) / 1000) * 1000);
      if (k < 1) requestAnimationFrame(pas);
    })(t0);
  }
  function dessiner() {
    var debut = aujourdhui(), mot = n > 1 ? D.des : D.un, m = mois + " " + (EN ? (mois > 1 ? "months" : "month") : "mois");
    $("[data-n]").textContent = n; $("[data-mot]").textContent = mot;
    $("[data-calcul]").textContent = n + " " + mot + " × " + m + " × " + argent(prix);
    $("[data-dates]").textContent = D.couvre.replace("{a}", jour(debut)).replace("{b}", jour(fin(debut, mois)));
    $("[data-soit-dit]").textContent = D.soit.replace("{m}", argent(prix * n));
    $("[data-soit-dit]").hidden = mois === 1;
    [].forEach.call(c.querySelectorAll("[data-mois]"), function (b) { b.setAttribute("aria-pressed", String(Number(b.dataset.mois) === mois)); });
    $("[data-pas='-1']").disabled = n === 1; $("[data-pas='1']").disabled = n === MAX;
    $("[data-devis]").setAttribute("data-message", D.message.replace("{n}", n > 1 ? D.plusieurs.replace("{n}", n) : D.une).replace("{d}", mois).replace("{t}", argent(prix * n * mois)).replace(/[\u00a0\u202f]/g, " ").replace("for 1 months", "for 1 month"));
    $("[data-acheter]").href = "/acheter/?utilisateurs=" + n + "&mois=" + mois;
    glisser(prix * n * mois);
  }
  c.addEventListener("click", function (e) {
    var b = e.target.closest("[data-pas], [data-mois]");
    if (!b) return;
    if (b.dataset.pas) n = suivant(Number(b.dataset.pas)); else mois = Number(b.dataset.mois);
    dessiner();
  });
  dessiner();

  // « Du premier au dernier jour » : les vraies dates d'une licence prise aujourd'hui.
  var t0 = aujourdhui(), bout = fin(t0, 12), rappel = new Date(bout), dates = document.querySelectorAll("[data-jour]");
  rappel.setUTCDate(rappel.getUTCDate() - 7);
  if (dates.length === 4) { dates[0].textContent = jour(t0); dates[2].textContent = jour(rappel); dates[3].textContent = jour(bout); }

  fetch("/api/boutique").then(function (r) { return r.ok ? r.json() : null; }).then(function (b) {
    if (!b) return;
    if (b.prix_utilisateur_mois > 0 && b.prix_utilisateur_mois !== prix) { prix = b.prix_utilisateur_mois; dessiner(); }
    if (b.ouvert) { $("[data-acheter]").hidden = false; $("[data-bientot]").hidden = true; }
  }, function () { /* hors ligne : le devis reste possible */ });
})();
