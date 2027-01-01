// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
/* Page « Installer » (ADR-0130) : reconnaît l'appareil, dit combien de temps prendra le téléchargement avec la connexion du
   moment, tient à jour le nom, le poids et l'empreinte du fichier, envoie la page vers l'ordinateur. Rien ne quitte le navigateur. */
(function () {
  "use strict";
  var $$ = function (s) { return [].slice.call(document.querySelectorAll(s)); };
  var EN = document.documentElement.lang === "en", L = function (fr, en) { return EN ? en : fr; };
  var UA = navigator.userAgent, ANDROID = /android/i.test(UA);
  var IOS = /iphone|ipad|ipod/i.test(UA) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
  var appareil = ANDROID ? "android" : /windows nt/i.test(UA) ? "windows" : IOS || /mac os x/i.test(UA) ? "navigateur" : "";

  var carte = document.querySelector('[data-appareil="' + appareil + '"]');
  if (carte) { carte.classList.add("ici"); carte.querySelector(".in-ici").hidden = false; }
  // Sur un téléphone Android, ses quatre étapes passent devant celles de l'ordinateur.
  var premiere = document.getElementById("windows"), android = document.getElementById("android");
  if (ANDROID && premiere && android && !location.hash) premiere.parentNode.insertBefore(android, premiere);

  /** « 25 minutes », « 1 h 10 » : arrondi vers le haut, pour que personne n'attende plus que promis. */
  function duree(megaoctets, debit) {
    var m = Math.ceil(megaoctets * 8 / debit / 60);
    if (m < 2) return L("une minute", "one minute");
    if (m < 60) return (m > 12 ? Math.ceil(m / 5) * 5 : m) + " minutes";
    var d = Math.ceil(m / 10) * 10, reste = d % 60;
    return Math.floor(d / 60) + " h" + (reste ? " " + reste : "");
  }
  // Le navigateur estime le débit sans rien envoyer. Il plafonne sa mesure à 10 mégabits : au-delà, c'est « ou moins ».
  var ligne = navigator.connection, debit = ligne && ligne.downlink, place = document.querySelector('[data-duree="' + appareil + '"]');
  if (place && debit > 0) {
    place.textContent = L("Environ ", "About ") + duree(Number(place.getAttribute("data-mo")), debit) + (debit >= 10 ? L(" ou moins", " or less") : "") + L(" avec votre connexion du moment.", " with your current connection.");
    place.hidden = false;
  }

  // Installer Ragoria pour Windows se fait sur un ordinateur : depuis un téléphone, la page s'envoie.
  var bloc = document.querySelector(".in-tel"), envoyer = bloc && bloc.querySelector("button");
  if (bloc && (ANDROID || IOS)) {
    bloc.hidden = false;
    var adresse = "https://ragoria.vercel.app" + (EN ? "/en" : "") + "/installer/#windows", libelle = envoyer.textContent;
    envoyer.addEventListener("click", function () {
      function copier() {
        if (!navigator.clipboard) { envoyer.textContent = adresse; return; }
        navigator.clipboard.writeText(adresse).then(function () {
          envoyer.textContent = envoyer.getAttribute("data-copie");
          setTimeout(function () { envoyer.textContent = libelle; }, 2600);
        }, function () { envoyer.textContent = adresse; });
      }
      if (!navigator.share) { copier(); return; }
      navigator.share({ title: document.title, url: adresse }).catch(function (e) { if (e && e.name !== "AbortError") copier(); });
    });
  }

  // Nom, poids et empreinte de la version en ligne, sans retoucher la page à chaque publication.
  if (window.fetch) fetch("/api/telechargement").then(function (r) { return r.ok ? r.json() : null; }).then(function (j) {
    var w = j && j.windows;
    if (!w || !/^\d+(\.\d+){1,3}$/.test(w.version || "")) return;
    $$("[data-fichier]").forEach(function (e) { e.textContent = "Ragoria_" + w.version + "_x64-setup.exe"; });
    if (w.taille > 0) $$("[data-poids]").forEach(function (e) { e.textContent = Math.round(w.taille / 1e6) + L(" Mo", " MB"); });
    if (/^[0-9a-f]{64}$/.test(w.sha256 || "")) $$("details[data-sha]").forEach(function (d) { d.querySelector("code[data-sha]").textContent = w.sha256; d.hidden = false; });
  }).catch(function () { /* la page donne déjà la version connue au moment de sa publication */ });
})();
