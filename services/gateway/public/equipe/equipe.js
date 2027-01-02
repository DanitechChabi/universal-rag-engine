// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// La page de l'équipe (ADR-0135 et 0136) : les demandes qui attendent, les postes des clients, les réglages. Pensée pour un
// téléphone. Tout ce qui vient d'un client passe par txt() avant d'être affiché.
(function () {
  "use strict";
  var vue = document.getElementById("vue"), haut = document.querySelector(".haut"), annonce = document.getElementById("annonce"), fin = 0, suivant = null;
  function $(s) { return vue.querySelector(s); }
  function txt(s) { return String(s === null || s === undefined ? "" : s).replace(/« /g, "«\u00a0").replace(/ »/g, "\u00a0»").replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); }
  function dire(t) { annonce.textContent = t; clearTimeout(fin); fin = setTimeout(function () { annonce.textContent = ""; }, 4500); }

  var SUJETS = { installation: "Installation", documents: "Documents", reponses: "Réponses", connexion: "Connexion", licence: "Licence et paiement", devis: "Devis", remboursement: "Remboursement", donnees: "Données personnelles", idee: "Idée", autre: "Autre" };
  var ETATS = { recue: "À répondre", en_cours: "En cours", repondue: "Répondue", close: "Fermée" };
  var PIECES = { base: "Base de données", recherche: "Recherche", lecture: "Lecture des documents", ia: "IA", ia_locale: "IA de l’ordinateur", ia_en_ligne: "IA en ligne", sauvegarde: "Sauvegarde", sources: "Dossiers et services reliés", disque: "Place sur le disque", memoire: "Mémoire" };
  var SOURCES = { local_files: "Fichiers locaux", user_upload: "Documents déposés", google_drive: "Google Drive", microsoft365: "Microsoft 365", onedrive: "OneDrive", dropbox: "Dropbox", notion: "Notion", slack: "Slack", imap: "Boîte mail", outlook: "Outlook", gmail: "Gmail", webdav: "Nextcloud", alfresco: "Alfresco", mfiles: "M-Files" };
  // Les codes que l'application envoie (core/src/urag_core/motifs.py et assistance.py), en clair.
  var TACHES = { lecture: "Lecture d’un document", source: "Lecture d’un dossier ou d’un service", ia: "Réponse de l’IA", bibliotheque: "Bibliothèque", index: "Remise en place", tache: "Tâche" };
  var RAISONS = {
    mot_de_passe: "protégé par un mot de passe", abime_ou_protege: "abîmé ou protégé", abime: "fichier abîmé", sans_texte: "aucun texte lisible", ocr_absent: "scan, lecture des images éteinte", format: "format non pris en charge",
    trop_gros: "trop gros", interrompue: "lecture interrompue", conversion: "conversion impossible", introuvable: "introuvable", injoignable: "ne répond pas", acces_refuse: "accès refusé", disque_plein: "disque plein",
    memoire: "mémoire insuffisante", quota: "limite du jour atteinte", essai_termine: "essai terminé", licence_finie: "licence arrivée à sa fin", autre: "autre raison", aucune: "aucune pour le moment", refusee: "accès refusé",
    a_reparer: "des documents lus sont à remettre en place", arretee: "arrêtée", ancienne: "elle date de plus de dix jours", echec: "la dernière a échoué", prudente: "mode prudent", erreur: "en erreur", installation: "installation en cours"
  };
  function raison(code) { var c = String(code || "").split(".").pop(); return RAISONS[c] || c.replace(/_/g, " "); }
  // Pour chaque signe : ce que c'est, et quoi faire. C'est la moitié du travail d'assistance.
  var QUOI = {
    silence: ["Plus de nouvelles depuis plus de trois jours", "L’ordinateur est éteint, sans connexion, ou Ragoria n’est plus ouvert. Écrivez au client si cela dure."],
    disque: ["Presque plus de place sur le disque", "Demandez-lui de libérer de la place, ou de déplacer le dossier de Ragoria sur un autre disque."],
    licence: ["La licence finit bientôt, ou est finie", "Proposez le renouvellement. Les jours déjà payés ne sont jamais repayés."],
    documents: ["Beaucoup de documents n’ont pas pu être lus", "Regardez la raison la plus fréquente plus bas : mot de passe, scan trop pâle, fichier abîmé."],
    sauvegarde: ["La sauvegarde a échoué", "Vérifiez la place sur le disque, puis faites lancer une sauvegarde à la main : Administration, Sauvegardes."],
    ia_locale: ["L’IA de l’ordinateur ne répond pas", "Souvent un manque de mémoire. Le client peut choisir l’IA en ligne en attendant : Administration, Intelligence artificielle."],
    ia_en_ligne: ["L’IA en ligne ne répond pas", "Regardez Réglages : une clé est peut-être épuisée. Sinon, la connexion du client bloque l’adresse."],
    ia: ["L’IA ne répond pas", "Demandez au client d’ouvrir Administration, Intelligence artificielle, et de toucher « Essayer »."],
    base: ["La base de données ne répond pas", "Faites redémarrer Ragoria. Si cela revient, demandez le fichier de diagnostic."],
    recherche: ["La recherche ne répond pas", "Faites redémarrer Ragoria. L’index se répare seul à l’ouverture."],
    lecture: ["La lecture des documents est arrêtée", "Faites redémarrer Ragoria. Les documents en attente reprennent où ils en étaient."],
    sources: ["Un dossier ou un service relié ne répond plus", "Le mot de passe a changé, ou le dossier a été déplacé : Administration, Connecteurs, « Relier de nouveau »."],
    memoire: ["Peu de mémoire libre", "Conseillez de fermer d’autres programmes, ou de garder l’IA en ligne."],
    // Quand la cause est connue, le conseil est plus précis.
    "ia_en_ligne.essai_termine": ["Son essai de l’IA en ligne est terminé", "Proposez la licence. En attendant, il peut installer l’IA de son ordinateur : Administration, Intelligence artificielle."],
    "ia_en_ligne.licence_finie": ["Sa licence est finie : l’IA en ligne s’est arrêtée", "Proposez le renouvellement. Ses documents et ses conversations ne bougent pas."],
    "ia_en_ligne.refusee": ["L’IA en ligne refuse son installation", "Faites-lui ouvrir Administration, Intelligence artificielle, puis « Tester ». Si le refus revient, regardez sa licence."],
    "ia_locale.prudente": ["L’IA de l’ordinateur tourne en mode prudent", "Elle s’est arrêtée plusieurs fois, souvent par manque de mémoire. Un modèle plus petit ou l’IA en ligne iront mieux."],
    "ia.aucune": ["Aucune IA ne répond chez lui", "La recherche marche, mais rien ne rédige. Faites-lui choisir une IA : Administration, Intelligence artificielle."],
    "recherche.a_reparer": ["Des documents lus ne sont plus retrouvables", "Administration, Activité, « Réparer » : rien n’est à relire, rien n’est supprimé."],
    "sauvegarde.ancienne": ["La dernière sauvegarde date de plus de dix jours", "Ragoria la fait seul quand il reste ouvert. À la main : Administration, Sauvegardes, « Sauvegarder maintenant »."],
    "sauvegarde.aucune": ["Aucune sauvegarde pour le moment", "À faire une première fois : Administration, Sauvegardes, « Sauvegarder maintenant »."],
    "sources.injoignable": ["Un dossier ou un service relié ne répond pas", "Un disque débranché, un partage éteint, ou pas de connexion. Ragoria reprend seul dès qu’il revient."],
    "sources.refusee": ["Un service relié refuse le mot de passe", "Il a changé, ou l’accès a été retiré : Administration, Connecteurs, « Relier de nouveau »."]
  };
  function quoi(a) { return QUOI[a.cause] || QUOI[a.code] || [a.code, "Demandez une photo de l’écran au client."]; }
  var MODELES = [
    ["Windows bloque", "Bonjour {nom},\n\nWindows affiche un avertissement parce que Ragoria est un logiciel récent. Touchez « Informations complémentaires », puis « Exécuter quand même ».\n\nToutes les étapes sont dessinées ici : https://ragoria.vercel.app/installer/\n\nSi un autre message apparaît, envoyez-moi une photo de l’écran."],
    ["Document pas lu", "Bonjour {nom},\n\nPouvez-vous me dire de quel type de fichier il s’agit, et s’il s’ouvre avec un mot de passe ? Dans Ragoria, « Vos documents » indique la raison à côté du nom du fichier.\n\nNe m’envoyez pas le document s’il est confidentiel."],
    ["Licence", "Bonjour {nom},\n\nVoici comment activer votre licence : Administration, Licence, « Activer une licence », puis choisissez le fichier reçu après l’achat.\n\nVous l’avez perdu ? Donnez-moi le numéro de commande, je vous le renvoie."],
    ["Besoin de détails", "Bonjour {nom},\n\nMerci pour votre message. Pour vous aider vite, dites-moi : ce que vous avez touché, ce que vous attendiez, et ce qui s’est affiché. Une photo de l’écran aide beaucoup."],
    ["C’est réglé", "Bonjour {nom},\n\nC’est réglé de notre côté. Pouvez-vous réessayer et me confirmer que tout va bien ?"]
  ];

  function appeler(chemin, corps) {
    return fetch("/api/admin/" + chemin, { method: corps ? "POST" : "GET", headers: corps ? { "content-type": "application/json", "x-ragoria-admin": "1" } : {}, body: corps ? JSON.stringify(corps) : undefined }).then(function (r) {
      if (r.status === 401) { suivant = location.hash; entrer(); throw new Error("connexion"); }
      return r.json().catch(function () { return {}; }).then(function (j) {
        if (!r.ok) throw new Error(j.message || "Le service ne répond pas. Réessayez.");
        return j;
      });
    }, function () { throw new Error("Pas de connexion. Réessayez."); });
  }
  function echec(e) { if (e.message !== "connexion") dire(e.message); }

  /* ——— Dates ——— */
  function il_y_a(d) {
    var s = Math.max(0, (Date.now() - Date.parse(d)) / 1000);
    return s < 90 ? "à l’instant" : s < 5400 ? "il y a " + Math.round(s / 60) + " min" : s < 129600 ? "il y a " + Math.round(s / 3600) + " h" : "il y a " + Math.round(s / 86400) + " jours";
  }
  function date(d, heure) { return d ? new Date(d).toLocaleString("fr-FR", heure ? { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" } : { day: "numeric", month: "long", year: "numeric" }) : "inconnue"; }
  function reste(limite) {
    var h = (Date.parse(limite) - Date.now()) / 3600000;
    return h < 0 ? ["panne", "en retard de " + Math.ceil(-h) + " h"] : h < 1 ? ["panne", "reste " + Math.max(1, Math.round(h * 60)) + " min"] : [h < 6 ? "attention" : "ok", "reste " + Math.floor(h) + " h"];
  }
  function duree(s) { return s === null ? "pas encore" : s < 5400 ? Math.max(1, Math.round(s / 60)) + " min" : Math.round(s / 360) / 10 + " h"; }
  function part(x) { return x === null ? "pas encore" : Math.round(x * 100) + " %"; }
  function etiquette(classe, t) { return '<span class="etat ' + classe + '">' + txt(t) + "</span>"; }

  /* ——— Entrée ——— */
  function entrer() {
    haut.hidden = true;
    vue.innerHTML = '<form class="entree"><h1>Équipe Ragoria</h1><label class="champ"><span>Mot de passe</span><input type="password" name="mdp" autocomplete="current-password" required></label><button class="b plein">Entrer</button><p class="aide">Le même mot de passe que pour les clés de l’IA.</p></form>';
    $("input").focus();
    $("form").addEventListener("submit", function (e) {
      e.preventDefault();
      var b = $("button"); b.disabled = true;
      fetch("/api/admin/session", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ mot_de_passe: $("input").value }) }).then(function (r) {
        if (r.ok) { annonce.textContent = ""; if (suivant) location.hash = suivant; return ouvrir(); }
        return r.json().then(function (j) { dire(j.message || "Entrée refusée."); b.disabled = false; $("input").select(); });
      }).catch(function () { dire("Pas de connexion. Réessayez."); b.disabled = false; });
    });
  }

  /* ——— Demandes ——— */
  function demandes() {
    vue.innerHTML = '<p class="attente">Lecture des demandes…</p>';
    return appeler("demandes").then(function (r) {
      var m = r.mesures, attente = r.demandes.filter(function (d) { return d.etat === "recue"; }).length;
      pastille("n-demandes", attente);
      vue.innerHTML = "<h1>Demandes des clients</h1>" +
        '<ul class="chiffres"><li><b>' + attente + "</b>à répondre</li><li" + (m.en_retard ? ' class="alerte"' : "") + "><b>" + m.en_retard + "</b>en retard</li><li><b>" + duree(m.delai_median_s) + "</b>délai habituel</li><li><b>" + part(m.satisfaits) + "</b>clients satisfaits</li></ul>" +
        '<div id="alertes"></div>' +
        (r.demandes.length ? '<ul class="liste">' + r.demandes.map(function (d) {
          var e = d.etat === "recue" ? reste(d.limite) : ["", ETATS[d.etat]];
          return '<li><button type="button" class="ligne" data-demande="' + txt(d.numero) + '"><span class="tete"><span>' + txt(d.nom || d.courriel || "+" + d.whatsapp) + "</span>" + etiquette(e[0], e[1]) + "</span><small>" + txt(SUJETS[d.sujet]) + ", " + il_y_a(d.cree) + (d.origine === "application" ? ", depuis l’application" : "") + "</small><small>" + (d.dernier.de === "equipe" ? "Vous : " : "") + txt(d.dernier.texte) + "</small></button></li>";
        }).join("") + "</ul>" : '<p class="vide">Aucune demande pour le moment.</p>');
      alertes($("#alertes"));
    }).catch(echec);
  }

  function demande(numero) {
    vue.innerHTML = '<p class="attente">Ouverture…</p>';
    return appeler("demandes", { numero: numero }).then(function (r) { montrerDemande(r.demande); }).catch(echec);
  }
  function montrerDemande(d) {
    var e = d.etat === "recue" ? reste(d.limite) : ["", ETATS[d.etat]], brouillon = "brouillon-" + d.numero;
    vue.innerHTML = '<button type="button" class="retour" data-partie="demandes">‹ Toutes les demandes</button><div class="rang"><h1>' + txt(d.nom || "Client") + "</h1>" + etiquette(e[0], e[1]) + "</div>" +
      '<dl class="bloc"><dt>Numéro</dt><dd>' + txt(d.numero) + "</dd><dt>Sujet</dt><dd>" + txt(SUJETS[d.sujet]) + "</dd>" + (d.courriel ? "<dt>Courriel</dt><dd>" + txt(d.courriel) + "</dd>" : "") + (d.whatsapp ? "<dt>WhatsApp</dt><dd>+" + txt(d.whatsapp) + "</dd>" : "") +
      (d.commande ? "<dt>Commande</dt><dd>" + txt(d.commande) + "</dd>" : "") + "<dt>Écrit depuis</dt><dd>" + (d.origine === "application" ? "l’application" : "le site, " + txt(d.page || "/")) + (d.langue === "en" ? ", en anglais" : "") + "</dd><dt>Reçue</dt><dd>" + date(d.cree, true) + "</dd></dl>" +
      (d.poste ? '<p><button type="button" class="b" data-poste="' + txt(d.poste) + '">Voir l’état de son ordinateur</button></p>' : "") +
      (d.avant.length ? '<details class="bloc"><summary>Ce que l’assistant lui avait répondu</summary>' + d.avant.map(function (x) { return '<div class="dit"><small>Question</small>' + txt(x.q) + '</div><div class="dit nous"><small>Assistant</small>' + txt(x.r) + "</div>"; }).join("") + "</details>" : "") +
      d.echanges.map(function (x) { return '<div class="dit' + (x.de === "equipe" ? " nous" : "") + '"><small>' + (x.de === "equipe" ? "Vous" : "Client") + ", " + date(x.le, true) + "</small>" + txt(x.texte) + "</div>"; }).join("") +
      (d.avis ? '<p class="bloc">' + (d.avis.satisfait ? "Le client est satisfait." : "Le client n’est pas satisfait.") + (d.avis.texte ? " « " + txt(d.avis.texte) + " »" : "") + "</p>" : "") +
      '<section class="bloc"><h2>Répondre</h2><div class="reponses">' + MODELES.map(function (m, i) { return '<button type="button" data-modele="' + i + '">' + txt(m[0]) + "</button>"; }).join("") + '</div><textarea id="reponse" aria-label="Votre réponse"></textarea><div class="rang">' +
      (d.courriel ? '<button type="button" class="b plein" data-par="courriel">Répondre par courriel</button>' : "") + (d.whatsapp ? '<button type="button" class="b or" data-par="whatsapp">Répondre sur WhatsApp</button>' : "") +
      '</div><p class="aide">Votre messagerie s’ouvre avec le texte prêt : il reste à l’envoyer. La réponse apparaît aussi sur le suivi du client.</p></section>' +
      '<section class="bloc"><h2>Notes, pour vous seul</h2>' + d.notes.map(function (n) { return '<p class="note"><small>' + date(n.le, true) + "</small><br>" + txt(n.texte) + "</p>"; }).join("") + '<label class="champ"><span>Ajouter une note</span><input id="note"></label><div class="rang"><button type="button" class="b" data-noter>Garder la note</button>' +
      (d.etat === "close" ? '<button type="button" class="b" data-etat="recue">Rouvrir</button>' : '<button type="button" class="b" data-etat="close">Fermer la demande</button>') + '<button type="button" class="b rouge" data-effacer>Effacer</button></div></section>';
    var zone = $("#reponse");
    try { zone.value = sessionStorage.getItem(brouillon) || ""; } catch (x) { /* sans brouillon */ }
    zone.addEventListener("input", function () { try { sessionStorage.setItem(brouillon, zone.value); } catch (x) { /* sans brouillon */ } });
    vue.onclick = function (ev) {
      var b = ev.target.closest("button");
      if (!b) return;
      if (b.hasAttribute("data-modele")) { zone.value = MODELES[+b.getAttribute("data-modele")][1].replace("{nom}", d.nom || "").replace("Bonjour ,", "Bonjour,"); zone.focus(); zone.setSelectionRange(0, 0); zone.scrollTop = 0; zone.dispatchEvent(new Event("input")); }
      if (b.hasAttribute("data-par")) {
        var t = zone.value.trim(), par = b.getAttribute("data-par");
        if (t.length < 2) { dire("Écrivez d’abord la réponse."); zone.focus(); return; }
        var lien = par === "courriel" ? "mailto:" + encodeURIComponent(d.courriel) + "?subject=" + encodeURIComponent("Votre demande " + d.numero + " (Ragoria)") + "&body=" + encodeURIComponent(t) : "https://wa.me/" + d.whatsapp + "?text=" + encodeURIComponent(t);
        agir({ geste: "repondre", texte: t, par: par }, b, "Réponse gardée. Envoyez-la depuis votre messagerie.").then(function (ok) {
          if (!ok) return;
          try { sessionStorage.removeItem(brouillon); } catch (x) { /* rien à retirer */ }
          if (par === "courriel") location.href = lien; else window.open(lien, "_blank", "noopener");
        });
      }
      if (b.hasAttribute("data-noter")) agir({ geste: "noter", texte: $("#note").value }, b, "Note gardée.");
      if (b.hasAttribute("data-etat")) agir({ geste: "etat", etat: b.getAttribute("data-etat") }, b, "C’est fait.");
      if (b.hasAttribute("data-effacer")) confirmer(b, "Effacer pour toujours ?", function () { appeler("demandes", { numero: d.numero, geste: "effacer" }).then(function () { dire("Demande effacée."); location.hash = "#demandes"; }).catch(echec); });
    };
    function agir(corps, b, dit) {
      b.disabled = true;
      return appeler("demandes", Object.assign({ numero: d.numero }, corps)).then(function (r) { dire(dit); montrerDemande(r.demande); return true; }).catch(function (x) { echec(x); b.disabled = false; return false; });
    }
  }
  /** Un deuxième toucher confirme ; au bout de cinq secondes, on revient en arrière. */
  function confirmer(b, question, faire) {
    if (b.getAttribute("data-sur")) return faire();
    var avant = b.textContent;
    b.setAttribute("data-sur", "1"); b.textContent = question;
    setTimeout(function () { b.removeAttribute("data-sur"); b.textContent = avant; }, 5000);
  }

  /* ——— Clients ——— */
  var NIVEAUX = { ok: "Tout va bien", attention: "À surveiller", panne: "En panne" };
  var APPAREILS = { ordinateur: "ordinateur", telephone: "téléphone", tablette: "tablette" };
  function nomDe(p) { return p.client || "Sans nom"; }
  function enPhrase(l) { var t = l.filter(Boolean).join(", "); return t.charAt(0).toUpperCase() + t.slice(1); }
  function lignePoste(p, titre, sous) {
    return '<li data-mots="' + txt((nomDe(p) + " " + p.poste + " " + p.version).toLowerCase()) + '"><button type="button" class="ligne" data-poste="' + txt(p.id) + '"><span class="tete"><span>' + txt(titre) + "</span>" + etiquette(p.niveau, NIVEAUX[p.niveau]) + "</span><small>" + txt(enPhrase(sous.concat("version " + (p.version || "inconnue")))) + "</small><small>Vu " + il_y_a(p.derniere) + (p.alertes.length ? ". " + txt(quoi(p.alertes[0])[0]) : "") + "</small></button></li>";
  }
  function clients() {
    vue.innerHTML = '<p class="attente">Lecture des postes…</p>';
    return appeler("postes").then(function (r) {
      var s = r.resume, versions = Object.keys(s.versions).sort(function (a, b) { return s.versions[b] - s.versions[a]; });
      pastille("n-clients", s.panne);
      vue.innerHTML = "<h1>Clients et postes</h1>" +
        '<ul class="chiffres"><li><b>' + s.clients + "</b>clients</li><li><b>" + s.total + "</b>postes</li><li" + (s.panne ? ' class="alerte"' : "") + "><b>" + s.panne + "</b>en panne</li><li><b>" + s.attention + "</b>à surveiller</li><li><b>" + s.actifs_24h + "</b>vus depuis hier</li></ul>" +
        (s.total ? '<p class="aide">Versions : ' + versions.map(function (v) { return txt(v) + " (" + s.versions[v] + (s.versions[v] > 1 ? " postes)" : " poste)"); }).join(", ") + '</p><label class="champ"><span>Chercher un client</span><input type="search" id="cherche"></label><ul class="liste">' + r.postes.map(function (p) {
          return lignePoste(p, nomDe(p), [p.poste, p.forme === "serveur" ? "serveur" : p.systeme]);
        }).join("") + '</ul><p class="aide">Seuls apparaissent les postes dont l’administrateur a accepté de partager l’état.</p>' : '<p class="vide">Aucun poste pour le moment. Un client apparaît ici quand il accepte, dans Ragoria, de partager l’état de son ordinateur : Administration, Assistance.</p>');
      var c = $("#cherche");
      if (c) c.addEventListener("input", function () { var q = c.value.trim().toLowerCase(); vue.querySelectorAll(".liste > li").forEach(function (li) { li.hidden = li.getAttribute("data-mots").indexOf(q) < 0; }); });
    }).catch(echec);
  }

  function poste(id) {
    vue.innerHTML = '<p class="attente">Ouverture…</p>';
    return appeler("postes", { id: id }).then(function (r) { montrerPoste(r.poste, r.demandes || [], r.autres || []); }).catch(echec);
  }
  function lignes(l) { return "<dl>" + l.filter(function (x) { return x[1] !== null && x[1] !== undefined && x[1] !== ""; }).map(function (x) { return "<dt>" + x[0] + "</dt><dd>" + txt(x[1]) + "</dd>"; }).join("") + "</dl>"; }
  function go(n) { return n === null ? null : String(n).replace(".", ",") + " Go"; }
  function mots(o, noms) { return Object.keys(o).map(function (k) { return ((noms && noms[k]) || k.replace(/[._]/g, " ")) + " : " + o[k]; }).join(", "); }
  function montrerPoste(p, l, autres) {
    var e = p.etat, niveau = p.alertes[0] ? p.alertes[0].niveau : "ok", trente = [];
    for (var i = 29; i >= 0; i--) { var j = new Date(Date.now() - i * 864e5).toISOString().slice(0, 10), v = p.jours.filter(function (x) { return x.jour === j; })[0]; trente.push('<i class="' + (v ? v.niveau : "rien") + '" title="' + j + '"></i>'); }
    vue.innerHTML = '<button type="button" class="retour" data-partie="clients">‹ Tous les postes</button><div class="rang"><h1>' + txt(e.client || "Sans nom") + "</h1>" + etiquette(niveau, NIVEAUX[niveau]) + "</div>" +
      '<p class="aide">' + txt(enPhrase([e.poste, e.forme === "serveur" ? "serveur" : "ordinateur", "version " + (e.version || "inconnue")])) + ". Dernière nouvelle " + il_y_a(p.derniere) + ".</p>" +
      p.alertes.map(function (a) { var q = quoi(a); return '<p class="faire ' + a.niveau + '"><b>' + txt(q[0]) + "</b>" + txt(q[1]) + "</p>"; }).join("") +
      '<section class="bloc"><h2>Les trente derniers jours</h2><div class="mois" role="img" aria-label="État jour par jour">' + trente.join("") + "</div></section>" +
      '<section class="bloc"><h2>Ce qui marche</h2>' + (e.pieces.length ? lignes(e.pieces.map(function (x) { return [PIECES[x.piece], { ok: "marche", attention: "à surveiller", panne: "ne répond pas", coupe: "non utilisé" }[x.etat] + (x.code ? " : " + raison(x.code) : "")]; })) : '<p class="aide">Pas encore transmis.</p>') + "</section>" +
      '<section class="bloc"><h2>L’ordinateur</h2>' + lignes([["Système", e.systeme], ["Processeur", e.coeurs === null ? null : e.coeurs + " cœurs"], ["Mémoire", e.memoire_go === null ? null : go(e.memoire_go) + (e.memoire_libre_go === null ? "" : ", dont " + go(e.memoire_libre_go) + " libres")], ["Place libre", go(e.disque_libre_go)], ["Installé", e.installe && date(e.installe)], ["Ouvert depuis", e.demarre && date(e.demarre, true)]]) + "</section>" +
      '<section class="bloc"><h2>Documents et IA</h2>' + lignes([["Documents lus", e.documents.lus], ["En attente", e.documents.attente], ["Non lus", mots(e.documents.erreurs, RAISONS)], ["D’où ils viennent", mots(e.documents.sources, SOURCES)], ["IA", { en_ligne: "en ligne, par Archivexa", locale: "sur l’ordinateur", compte: "son propre compte", aucune: "aucune" }[e.ia.mode]], ["Modèle", e.ia.modele], ["Questions, 7 jours", e.ia.questions_7j], ["Sans réponse, 7 jours", e.ia.sans_reponse_7j]]) + "</section>" +
      '<section class="bloc"><h2>Sessions ouvertes</h2>' + (e.sessions.length ? lignes(e.sessions.map(function (s) { return [s.role.charAt(0).toUpperCase() + s.role.slice(1), [APPAREILS[s.appareil], s.systeme, s.depuis ? "depuis le " + date(s.depuis, true) : "", s.vue ? "actif " + il_y_a(s.vue) : ""].filter(Boolean).join(", ")]; })) : '<p class="aide">Aucune session ouverte.</p>') + lignes([["Comptes", e.personnes.comptes], ["Actifs, 7 jours", e.personnes.actives_7j]]) + "</section>" +
      '<section class="bloc"><h2>Licence et sauvegarde</h2>' + lignes([["Forfait", e.licence.numero ? "licence" + (p.type === "licence" ? "" : " déclarée, à vérifier") : "essai ou gratuit"], ["Numéro", e.licence.numero], ["Utilisateurs", e.licence.utilisateurs], ["Jusqu’au", e.licence.fin && date(e.licence.fin)], ["Sauvegarde", { ok: "réussie", echec: "en échec", aucune: "jamais faite" }[e.sauvegarde.etat]], ["Dernière", e.sauvegarde.derniere && date(e.sauvegarde.derniere, true)], ["Versions", p.versions.map(function (v) { return v.version + " le " + date(v.le); }).join(", ")]]) + "</section>" +
      (e.erreurs.length ? '<section class="bloc"><h2>Dernières erreurs</h2>' + lignes(e.erreurs.map(function (x) { return [date(x.le, true), (TACHES[x.code.split(".")[0]] || x.code) + " : " + raison(x.code) + (x.fois > 1 ? ", " + x.fois + " fois" : "")]; })) + "</section>" : "") +
      (l.length ? '<section class="bloc"><h2>Ses demandes</h2><ul class="liste">' + l.map(function (d) { return '<li><button type="button" class="ligne" data-demande="' + txt(d.numero) + '"><span class="tete"><span>' + txt(SUJETS[d.sujet]) + "</span>" + etiquette("", ETATS[d.etat]) + "</span><small>" + txt(d.numero) + ", " + date(d.cree) + "</small></button></li>"; }).join("") + "</ul></section>" : "") +
      (autres.length ? '<section class="bloc"><h2>Ses autres postes</h2><ul class="liste">' + autres.map(function (x) { return lignePoste(x, x.poste || "Sans nom", [x.forme === "serveur" ? "serveur" : x.systeme]); }).join("") + "</ul></section>" : "") +
      '<section class="bloc"><h2>Écrire dans son Ragoria</h2>' + (p.message ? '<div class="dit nous"><small>' + date(p.message.le, true) + (p.message.lu ? ", lu" : p.message.recu ? ", arrivé" : ", pas encore arrivé") + "</small>" + txt(p.message.texte) + "</div>" : "") + '<textarea id="message" aria-label="Message à l’administrateur du poste"></textarea><div class="rang"><button type="button" class="b plein" data-geste="message">Envoyer</button>' + (p.message ? '<button type="button" class="b" data-geste="oublier">Retirer le message</button>' : "") + '</div><p class="aide">Il s’affiche en haut de Ragoria, chez l’administrateur seulement : dans les dix minutes s’il y est, sinon à sa prochaine visite. Il peut vous répondre de là.</p></section>' +
      '<section class="bloc"><h2>Notes, pour vous seul</h2>' + p.notes.map(function (n) { return '<p class="note"><small>' + date(n.le, true) + "</small><br>" + txt(n.texte) + "</p>"; }).join("") + '<label class="champ"><span>Ajouter une note</span><input id="note"></label><div class="rang"><button type="button" class="b" data-geste="noter">Garder la note</button><button type="button" class="b rouge" data-effacer>Effacer ce poste</button></div></section>';
    vue.onclick = function (ev) {
      var b = ev.target.closest("button");
      if (!b) return;
      var g = b.getAttribute("data-geste");
      if (g) {
        b.disabled = true;
        appeler("postes", { id: p.id, geste: g, texte: g === "message" ? $("#message").value : g === "noter" ? $("#note").value : undefined }).then(function (r) { dire(g === "message" ? "Message envoyé. Vous verrez ici quand il sera arrivé, puis lu." : "C’est fait."); montrerPoste(r.poste, l, autres); }).catch(function (x) { echec(x); b.disabled = false; });
      }
      if (b.hasAttribute("data-effacer")) confirmer(b, "Effacer pour toujours ?", function () { appeler("postes", { id: p.id, geste: "effacer" }).then(function () { dire("Poste effacé."); location.hash = "#clients"; }).catch(echec); });
    };
  }

  /* ——— Être prévenu sur ce téléphone ——— */
  function appareil() { var u = navigator.userAgent; return (/Android/.test(u) ? "Téléphone Android" : /iPhone|iPad/.test(u) ? "iPhone ou iPad" : /Windows/.test(u) ? "Ordinateur Windows" : /Mac/.test(u) ? "Mac" : "Appareil") + (/Edg\//.test(u) ? ", Edge" : /Firefox\//.test(u) ? ", Firefox" : /Chrome\//.test(u) ? ", Chrome" : ""); }
  function octets(s) { var b = atob(s.replace(/-/g, "+").replace(/_/g, "/")), t = new Uint8Array(b.length); for (var i = 0; i < b.length; i++) t[i] = b.charCodeAt(i); return t; }
  /** Le petit programme des alertes doit être en marche avant qu'on l'abonne. */
  function enMarche(sw) {
    var w = sw.active || sw.waiting || sw.installing;
    return sw.active || !w ? Promise.resolve(sw) : new Promise(function (ok) { w.addEventListener("statechange", function () { if (w.state === "activated") ok(sw); }); });
  }
  function alertes(zone) {
    if (!("serviceWorker" in navigator) || !("PushManager" in window)) { zone.innerHTML = '<p class="bloc aide">Ce navigateur ne sait pas prévenir. Ouvrez cette page dans Chrome, sur votre téléphone.</p>'; return; }
    Promise.all([appeler("alertes"), navigator.serviceWorker.register("/equipe/alerte.js", { scope: "/equipe/" })]).then(function (r) {
      return r[1].pushManager.getSubscription().then(function (a) {
        dessiner(r[0], r[1], a);
        // Inscrit avant que les alertes sachent parler des postes : l'appareil donne ses clés, sans rien demander.
        if (a && r[0].appareils.some(function (x) { return !x.complet; })) inscrire(a).catch(function () {});
      });
    }).catch(echec);
    function inscrire(a) { return appeler("alertes", { adresse: a.endpoint, cles: a.toJSON().keys, appareil: appareil() }); }
    function dessiner(etat, sw, abonne) {
      zone.innerHTML = '<div class="bloc"><div class="rang">' + (abonne ? '<button type="button" class="b" data-essai>Essayer l’alerte</button><button type="button" class="b" data-couper>Ne plus me prévenir ici</button>' : '<button type="button" class="b or" data-prevenir>Me prévenir sur ce téléphone</button>') + "</div>" +
        '<p class="aide">' + (etat.appareils.length ? "Prévenus : " + etat.appareils.map(function (x) { return txt(x.appareil); }).join(" ; ") + "." : "Personne n’est encore prévenu quand un client écrit, ou quand un poste tombe en panne.") + "</p></div>";
      zone.onclick = function (ev) {
        var b = ev.target.closest("button");
        if (!b) return;
        b.disabled = true;
        var suite;
        if (b.hasAttribute("data-essai")) suite = appeler("alertes", { geste: "essayer" }).then(function (r) { dire(r.prevenus ? "Alerte envoyée." : "Aucun appareil n’a répondu."); b.disabled = false; });
        else if (b.hasAttribute("data-couper")) suite = abonne.unsubscribe().then(function () { return appeler("alertes", { geste: "retirer", id: etat.ici || etat.appareils[0].id }); }).then(function (r) { dessiner(Object.assign(etat, r), sw, null); });
        else suite = Notification.requestPermission().then(function (p) {
          if (p !== "granted") throw new Error("Votre téléphone refuse les notifications de cette page. Autorisez-les dans ses réglages.");
          return enMarche(sw);
        }).then(function () {
          return sw.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: octets(etat.cle) });
        }).then(function (a) { abonne = a; return inscrire(a); }).then(function (r) { etat.ici = r.appareils[0].id; dessiner(Object.assign(etat, r), sw, abonne); dire("C’est réglé : vous serez prévenu ici."); });
        suite.catch(function (x) { echec(x); b.disabled = false; });
      };
    }
  }

  function reglages() {
    vue.innerHTML = '<h1>Réglages</h1><section class="bloc" id="copie"><h2>Copie de sécurité</h2><p class="aide">Lecture…</p></section><p class="bloc"><a class="b" href="/admin">Clés de l’IA, recherche web et stockage</a></p><p class="bloc"><button type="button" class="b rouge" data-sortir>Se déconnecter</button></p>';
    window.RagoriaCopie($("#copie"), { txt: txt, appeler: appeler, dire: dire, echec: echec, date: date, il_y_a: il_y_a, confirmer: confirmer });
    $("[data-sortir]").addEventListener("click", function () { fetch("/api/admin/session", { method: "DELETE", headers: { "x-ragoria-admin": "1" } }).then(function () { suivant = null; entrer(); }); });
  }

  /* ——— Navigation : l'adresse dit où l'on est, le bouton « retour » du téléphone marche ——— */
  function pastille(id, n) { var p = document.getElementById(id); p.hidden = !n; p.textContent = n; }
  function ouvrir() {
    var a = location.hash.slice(1).split("/"), partie = { demandes: demandes, clients: clients, reglages: reglages }[a[0]] ? a[0] : "demandes";
    haut.hidden = false; vue.onclick = null;
    document.querySelectorAll(".haut [data-partie]").forEach(function (b) { if (b.getAttribute("data-partie") === partie) b.setAttribute("aria-current", "page"); else b.removeAttribute("aria-current"); });
    window.scrollTo(0, 0);
    if (a[1]) return partie === "clients" ? poste(a[1]) : demande(a[1]);
    return { demandes: demandes, clients: clients, reglages: reglages }[partie]();
  }
  document.addEventListener("click", function (e) {
    var b = e.target.closest("[data-partie], [data-demande], [data-poste]");
    if (!b) return;
    var vers = b.hasAttribute("data-demande") ? "#demandes/" + b.getAttribute("data-demande") : b.hasAttribute("data-poste") ? "#clients/" + b.getAttribute("data-poste") : "#" + b.getAttribute("data-partie");
    if (location.hash === vers) ouvrir(); else location.hash = vers;
  });
  window.addEventListener("hashchange", ouvrir);
  // Une notification touchée alors que la page est déjà ouverte.
  if ("serviceWorker" in navigator) navigator.serviceWorker.addEventListener("message", function (e) {
    var vers = { "/equipe#demandes": "#demandes", "/equipe#clients": "#clients", "/equipe#reglages": "#reglages" }[e.data && e.data.ou];
    if (vers && location.hash !== vers) location.hash = vers; else if (vers) ouvrir();
  });
  ouvrir();
  // Rafraîchie quand on y revient, ou toutes les deux minutes si l'on regarde la liste.
  function relire() { if (!document.hidden && !haut.hidden && location.hash.indexOf("/") < 0 && location.hash !== "#reglages" && !vue.contains(document.activeElement)) ouvrir(); }
  document.addEventListener("visibilitychange", relire);
  setInterval(relire, 120000);
})();
