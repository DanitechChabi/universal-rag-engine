// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
/* Suivre sa demande (ADR-0135). Le lien reçu à l'envoi porte le numéro et sa clé après le « # » : le navigateur ne les met dans
   aucune adresse demandée au serveur. Les demandes envoyées depuis cet appareil se retrouvent aussi sans le lien. */
(function () {
  "use strict";
  var bloc = document.getElementById("suivi"), vue = document.getElementById("suivi-vue");
  if (!bloc || !window.fetch) return;
  var EN = document.documentElement.lang === "en";
  var T = EN ? {
    lecture: "Opening your request…", pas: ["Received", "Answered", "Solved"], avant: "Reply by", vous: "You", nous: "The Ragoria team", ecrire: "Add something", envoyer: "Send", regle: "It is solved",
    avis: "Did our reply solve your problem?", oui: "Yes", non: "Not yet", merci: "Thank you. You can write here again if it comes back.", suite: "Thank you for telling us. We are looking at it again and will reply within 24 hours.", quoi: "What is still not working?",
    effacer: "Delete this request", sur: "Delete it for good?", efface: "Your request has been deleted. Nothing of it remains with us.", panne: "The request could not be opened. Check your connection, then try again.", encore: "Try again", autres: "Your other requests", vide: "Write your message first.", envoye: "Your message has been sent.",
    sujets: { installation: "Opening Ragoria", documents: "Your documents", reponses: "The answers", connexion: "Your account", licence: "Your licence", remboursement: "Refund", donnees: "Personal data", idee: "An idea", autre: "Your question" },
  } : {
    lecture: "Ouverture de votre demande…", pas: ["Reçue", "Répondue", "Réglée"], avant: "Réponse au plus tard", vous: "Vous", nous: "L’équipe Ragoria", ecrire: "Ajouter quelque chose", envoyer: "Envoyer", regle: "C’est réglé",
    avis: "Notre réponse a-t-elle réglé votre problème ?", oui: "Oui", non: "Pas encore", merci: "Merci. Vous pouvez écrire de nouveau ici si cela revient.", suite: "Merci de nous le dire. Nous reprenons votre demande et vous répondons sous 24 heures.", quoi: "Qu’est-ce qui ne marche toujours pas ?",
    effacer: "Effacer cette demande", sur: "Effacer pour de bon ?", efface: "Votre demande est effacée. Il n’en reste rien chez nous.", panne: "La demande ne s’ouvre pas. Vérifiez votre connexion, puis réessayez.", encore: "Réessayer", autres: "Vos autres demandes", vide: "Écrivez d’abord votre message.", envoye: "Votre message est envoyé.",
    sujets: { installation: "Ouvrir Ragoria", documents: "Vos documents", reponses: "Les réponses", connexion: "Votre compte", licence: "Votre licence", remboursement: "Remboursement", donnees: "Données personnelles", idee: "Une idée", autre: "Votre question" },
  };
  function txt(s) { return String(s === null || s === undefined ? "" : s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }
  function miennes() { try { return JSON.parse(localStorage.getItem("ragoria-demandes")) || []; } catch (e) { return []; } }
  function garder(l) { try { localStorage.setItem("ragoria-demandes", JSON.stringify(l.slice(-5))); } catch (e) { /* navigation privée */ } }
  function quand(iso) { return new Date(iso).toLocaleString(EN ? "en-GB" : "fr-FR", { weekday: "long", day: "numeric", month: "long", hour: "2-digit", minute: "2-digit" }); }
  /** La demande du lien, ou la dernière envoyée d'ici. */
  function choisie() {
    var m = location.hash.match(/^#suivi\/([^/]+)\/([^/]+)$/), l = miennes();
    return m ? { numero: decodeURIComponent(m[1]), jeton: decodeURIComponent(m[2]), lien: true } : l[l.length - 1] || null;
  }
  function appeler(d, plus) {
    return fetch("/api/aide", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(Object.assign({ action: "suivre", numero: d.numero, jeton: d.jeton, langue: EN ? "en" : "fr" }, plus)) })
      .then(function (r) { return r.json().then(function (j) { if (!r.ok) { var e = new Error(j.message || T.panne); e.statut = r.status; throw e; } return j; }); });
  }

  function ouvrir(d, demande) {
    bloc.hidden = false;
    vue.innerHTML = "<p>" + T.lecture + "</p>";
    return appeler(d).then(function (f) {
      // Ouverte avec le lien sur un nouvel appareil : il s'en souviendra.
      var l = miennes(), i = l.findIndex(function (x) { return x.numero === d.numero; }), fiche = { numero: d.numero, jeton: d.jeton, limite: f.limite, lue: f.etat === "repondue" || f.etat === "close" };
      if (i < 0) l.push(fiche); else l[i] = fiche;
      garder(l);
      dessiner(d, f);
    }).catch(function (e) {
      if (e.statut === 404 && !demande) { garder(miennes().filter(function (x) { return x.numero !== d.numero; })); bloc.hidden = true; return; }
      vue.innerHTML = '<p class="su-erreur">' + txt(e.statut ? e.message : T.panne) + '</p><div class="su-btns"><button type="button" class="btn btn-line">' + T.encore + "</button></div>";
      vue.querySelector("button").onclick = function () { ouvrir(d, demande); };
    });
  }
  function dessiner(d, f, mot) {
    var rang = { recue: 1, en_cours: 1, repondue: 2, close: 3 }[f.etat], autres = miennes().filter(function (x) { return x.numero !== f.numero; });
    vue.innerHTML = '<div class="su"><div class="su-tete"><b>' + txt(T.sujets[f.sujet]) + "</b><span>" + txt(f.numero) + (f.limite ? ". " + T.avant + " : " + quand(f.limite) : "") + '</span></div><ol class="su-pas">' + T.pas.map(function (p, i) { return '<li class="' + (i < rang ? "fait" : "") + '">' + p + "</li>"; }).join("") + "</ol>" +
      f.echanges.map(function (x) { return '<div class="su-dit' + (x.de === "equipe" ? " nous" : "") + '"><small>' + (x.de === "equipe" ? T.nous : T.vous) + ", " + quand(x.le) + "</small>" + txt(x.texte) + "</div>"; }).join("") +
      (f.etat === "repondue" && !f.avis ? '<div class="su-avis"><p>' + T.avis + '</p><div class="su-btns"><button type="button" class="btn btn-gold" data-avis="oui">' + T.oui + '</button><button type="button" class="btn btn-line" data-avis="non">' + T.non + "</button></div></div>" : "") +
      (mot ? '<div class="su-avis" role="status"><p>' + mot + "</p></div>" : "") +
      '<form><label for="su-t">' + T.ecrire + '</label><textarea id="su-t" maxlength="3000"></textarea><p class="su-erreur" role="alert" hidden></p><div class="su-btns"><button class="btn btn-ink">' + T.envoyer + "</button>" + (f.etat === "close" ? "" : '<button type="button" class="btn btn-line" data-fermer>' + T.regle + "</button>") + "</div></form>" +
      '<button type="button" class="su-effacer">' + T.effacer + "</button>" +
      (autres.length ? '<div class="su-liste" role="group" aria-label="' + T.autres + '">' + autres.map(function (x) { return '<button type="button" data-n="' + txt(x.numero) + '">' + txt(x.numero) + "</button>"; }).join("") + "</div>" : "") + "</div>";
    var form = vue.querySelector("form"), zone = form.querySelector("textarea"), E = form.querySelector(".su-erreur"), negatif = false;
    function agir(plus, dit) {
      var b = vue.querySelectorAll("button");
      [].forEach.call(b, function (x) { x.disabled = true; });
      E.hidden = true;
      appeler(d, plus).then(function (n) { dessiner(d, n, dit); }, function (e) { [].forEach.call(b, function (x) { x.disabled = false; }); E.textContent = e.statut ? e.message : T.panne; E.hidden = false; });
    }
    form.onsubmit = function (e) {
      e.preventDefault();
      if (zone.value.trim().length < 2) { E.textContent = T.vide; E.hidden = false; zone.focus(); return; }
      if (negatif) agir({ geste: "avis", satisfait: false, texte: zone.value }, T.suite); else agir({ geste: "ajouter", texte: zone.value }, T.envoye);
    };
    vue.onclick = function (e) {
      var a = e.target.closest("[data-avis]"), x = e.target.closest("[data-n]");
      if (a && a.getAttribute("data-avis") === "oui") agir({ geste: "avis", satisfait: true }, T.merci);
      if (a && a.getAttribute("data-avis") === "non") { form.querySelector("label").textContent = T.quoi; zone.focus(); zone.scrollIntoView({ block: "center" }); negatif = true; }
      if (e.target.closest("[data-fermer]")) agir({ geste: "fermer" }, T.merci);
      var ef = e.target.closest(".su-effacer");
      if (ef && ef.textContent !== T.sur) { ef.textContent = T.sur; setTimeout(function () { ef.textContent = T.effacer; }, 5000); }
      else if (ef) appeler(d, { geste: "effacer" }).then(function () { garder(miennes().filter(function (y) { return y.numero !== d.numero; })); vue.innerHTML = '<p role="status">' + T.efface + "</p>"; history.replaceState(null, "", location.pathname); }, function () { E.textContent = T.panne; E.hidden = false; });
      if (x) { var c = miennes().filter(function (y) { return y.numero === x.getAttribute("data-n"); })[0]; if (c) ouvrir(c, true); }
    };
  }

  function partir() {
    var d = choisie();
    if (!d) return;
    ouvrir(d, d.lien).then(function () { if (d.lien) bloc.scrollIntoView(); });
  }
  window.addEventListener("hashchange", function () { if (/^#suivi\//.test(location.hash)) partir(); });
  partir();
})();
