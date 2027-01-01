// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
/* L'assistant du site (ADR-0135), en trois étages : une réponse toute prête, trouvée sur l'appareil ; sinon une réponse rédigée
   par l'IA avec les pages du site, et la phrase qui la prouve ; sinon une personne, sous 24 heures. Sans script, le bouton est
   un lien vers la page Assistance. Rien n'est chargé avant le premier clic. */
(function () {
  "use strict";
  var lien = document.getElementById("aide");
  if (!lien || !window.HTMLDialogElement || !window.fetch || !window.Promise) return;
  var EN = document.documentElement.lang === "en", CHEMIN = location.pathname.replace(/^\/en(?=\/)/, "");
  var T = EN ? {
    titre: "Ragoria assistant", sous: "It answers with the pages of this site.", fermer: "Close", bonjour: "Hello. Write your question: I answer, and I show you where it is written.",
    champ: "Your question", envoyer: "Ask", personne: "Talk to a person", sous24: "Reply within 24 hours",
    note: "Write nothing confidential. A question with no ready answer goes through an online AI.", plus: "Learn more", confidentialite: "/en/confidentialite/",
    ici: "It is written here", pages: "The pages where it is written", ia: "Written by an AI from the pages of this site", cherche: "Looking through the pages of this site…",
    question: "Did you get your answer?", oui: "Yes", non: "Not yet", ravi: "Good. I am here if another question comes up.", iaPlusLoin: "Look further with the AI", aussi: "See also",
    inconnu: "I did not find that on this site. A person on the team can answer you within 24 hours.", demain: "The AI has answered its share of questions for today. A person on the team can answer you within 24 hours.",
    instant: "The AI is not answering right now. Try again in a moment, or ask a person on the team.", horsligne: "There is no connection. Your question is kept here: send it again when you are back online.", reessayer: "Try again",
    f: { titre: "Talk to a person", dit: "Someone on the team reads your message and replies within 24 hours.", message: "What is happening?", contact: "Your email or WhatsApp number", contactAide: "We reply there. Write the country code: +229…", nom: "Your name (optional)", joindre: "Include this conversation with the assistant", envoyer: "Send my request", envoi: "Sending…", retour: "Back to the assistant",
      garde: "We keep your message and contact details to answer you, for one year after the last exchange. ", droits: "Your rights", manqueM: "Tell us what happens, in one sentence at least.", manqueC: "Leave an email address or a WhatsApp number." },
    ok: "Your request has been sent", numero: "Number", avant: "Reply by", suivre: "Follow my request", suite: "/en/assistance/", copie: "Keep this link: it opens your request, and only yours.",
    repondu: "We have replied to your request", lire: "Read the reply", aujourdhui: "today at", demainA: "tomorrow at", le: "on", panne: "It could not be sent. Try again, or write to read.archicorp@gmail.com.", vous: "You", moi: "Assistant", effacer: "Clear",
  } : {
    titre: "Assistant Ragoria", sous: "Il répond avec les pages de ce site.", fermer: "Fermer", bonjour: "Bonjour. Écrivez votre question : je réponds, et je vous montre où c’est écrit.",
    champ: "Votre question", envoyer: "Demander", personne: "Parler à une personne", sous24: "Réponse sous 24 heures",
    note: "N’écrivez rien de confidentiel. Une question sans réponse toute prête passe par une IA en ligne.", plus: "En savoir plus", confidentialite: "/confidentialite/",
    ici: "C’est écrit ici", pages: "Les pages où c’est écrit", ia: "Rédigé par une IA avec les pages de ce site", cherche: "Je cherche dans les pages du site…",
    question: "Avez-vous votre réponse ?", oui: "Oui", non: "Pas encore", ravi: "Parfait. Je reste là si une autre question vous vient.", iaPlusLoin: "Chercher plus loin avec l’IA", aussi: "Voir aussi",
    inconnu: "Je ne l’ai pas trouvé sur ce site. Une personne de l’équipe peut vous répondre sous 24 heures.", demain: "L’IA a répondu à toutes les questions prévues pour aujourd’hui. Une personne de l’équipe peut vous répondre sous 24 heures.",
    instant: "L’IA ne répond pas en ce moment. Réessayez dans un instant, ou demandez à une personne de l’équipe.", horsligne: "Il n’y a pas de connexion. Votre question reste ici : renvoyez-la quand Internet revient.", reessayer: "Réessayer",
    f: { titre: "Parler à une personne", dit: "Quelqu’un de l’équipe lit votre message et vous répond sous 24 heures.", message: "Que se passe-t-il ?", contact: "Votre courriel ou votre numéro WhatsApp", contactAide: "La réponse arrive là. Hors du Bénin, écrivez l’indicatif : +228…", nom: "Votre nom (facultatif)", joindre: "Joindre cette conversation avec l’assistant", envoyer: "Envoyer ma demande", envoi: "Envoi…", retour: "Revenir à l’assistant",
      garde: "Nous gardons votre message et votre contact pour vous répondre, un an après le dernier échange. ", droits: "Vos droits", manqueM: "Décrivez ce qui vous arrive, en une phrase au moins.", manqueC: "Laissez un courriel ou un numéro WhatsApp." },
    ok: "Votre demande est envoyée", numero: "Numéro", avant: "Réponse au plus tard", suivre: "Suivre ma demande", suite: "/assistance/", copie: "Gardez ce lien : il ouvre votre demande, et elle seule.",
    repondu: "Nous avons répondu à votre demande", lire: "Lire la réponse", aujourdhui: "aujourd’hui à", demainA: "demain à", le: "le", panne: "L’envoi n’a pas marché. Réessayez, ou écrivez à read.archicorp@gmail.com.", vous: "Vous", moi: "Assistant", effacer: "Effacer",
  };
  var PERSONNE = EN ? /\b(?:human|person|agent|someone|advisor|support|call me|talk to)\b/i : /\b(?:humain|agent|conseill\w+|quelqu['’]un|une personne|vraie personne|assistance|rappel\w+[- ]moi|parler (?:a|à|avec))\b/i;
  var SALUT = /^(?:bonjour|bonsoir|salut|coucou|hello|hi|hey|good (?:morning|afternoon|evening))[\s.,!?]*$/i, MERCI = /^(?:merci(?: beaucoup| bien)?|thanks?(?: you)?|ok|d['’]accord|super|parfait|great)[\s.,!?]*$/i;
  var boite = null, fil, form, champ, moteur = null, O, R, Q, echanges = [], ouvertA = 0, occupe = false, dernier = null;

  function txt(s) { return String(s === null || s === undefined ? "" : s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }
  function gras(s) { return txt(s).replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>"); }
  function ico(id) { return '<svg class="i" aria-hidden="true"><use href="#' + id + '"/></svg>'; }
  function lire(stock, cle) { try { return JSON.parse(stock.getItem(cle)); } catch (e) { return null; } }
  function garder(stock, cle, v) { try { if (v === null) stock.removeItem(cle); else stock.setItem(cle, JSON.stringify(v)); } catch (e) { /* navigation privée : rien n'est gardé */ } }

  function script(src) { return new Promise(function (ok, non) { var s = document.createElement("script"); s.src = src; s.onload = ok; s.onerror = function () { s.remove(); non(new Error(src)); }; document.head.appendChild(s); }); }
  /** Les outils de mots et les réponses toutes prêtes : chargés une fois, au premier besoin. */
  function preparer() {
    return moteur || (moteur = (window.RagoriaEssai ? Promise.resolve() : script(lien.getAttribute("data-essai")))
      .then(function () { return Promise.all([window.RagoriaQuestions ? 0 : script(lien.getAttribute("data-moteur")), window.RAGORIA_QUESTIONS ? 0 : script(lien.getAttribute("data-fiches"))]); })
      .then(function () { O = window.RagoriaEssai.outils; R = window.RagoriaQuestions; Q = window.RAGORIA_QUESTIONS; })
      .catch(function (e) { moteur = null; throw e; }));
  }
  function appeler(corps) {
    return fetch("/api/aide", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(Object.assign({ langue: EN ? "en" : "fr" }, corps)) })
      .then(function (r) { return r.json().then(function (j) { j.statut = r.status; return j; }); });
  }

  /* ——— Le fil ——— */
  function poser(html, classe) {
    var d = document.createElement("div");
    d.className = "as-m " + classe;
    d.innerHTML = html;
    fil.appendChild(d);
    // On voit le début de la réponse, pas sa fin.
    fil.scrollTop = classe.indexOf("as-moi") >= 0 && fil.children.length > 2 ? fil.scrollHeight : d.offsetTop - 12;
    return d;
  }
  function memoriser() { garder(sessionStorage, "ragoria-aide", echanges.length ? echanges.slice(-12) : null); }
  function surPage(s) { return (R && R.adresse ? R.adresse(s, "fragmentDirective" in document) : s[0] + (s[3] ? "#" + s[3] : "")); }
  function feuille(s) { return '<a class="as-page" href="' + txt(surPage(s)) + '"><small>' + txt(s[1]) + "</small>" + (s[2] ? "<mark>" + txt(s[2]) + "</mark>" : "") + "</a>"; }
  /** Une réponse : { texte, sources: [[chemin, page, phrase, ancre]], ia, aussi } */
  function montrer(rep, sansQuestion) {
    var d = poser('<p class="as-dit">' + gras(rep.texte) + "</p>" +
      (rep.sources && rep.sources.length ? '<p class="as-ici">' + ico("i-ici") + (rep.sources.length > 1 ? T.pages : T.ici) + "</p>" + rep.sources.map(feuille).join("") : "") +
      (rep.ia ? '<p class="as-ia">' + T.ia + "</p>" : "") +
      (rep.aussi && rep.aussi.length ? '<p class="as-aussi"><span>' + T.aussi + "</span>" + rep.aussi.map(puce).join("") + "</p>" : ""), "as-bot");
    if (!sansQuestion) avis(d, rep);
    return d;
  }
  function puce(q) { return '<button type="button" data-q="' + txt(q) + '">' + txt(q) + "</button>"; }
  function avis(d, rep) {
    var p = document.createElement("div");
    p.className = "as-avis";
    p.innerHTML = "<span>" + T.question + '</span><button type="button" data-oui>' + T.oui + '</button><button type="button" data-non>' + T.non + "</button>";
    d.appendChild(p);
    p.querySelector("[data-oui]").onclick = function () { p.textContent = T.ravi; };
    p.querySelector("[data-non]").onclick = function () {
      // Une réponse toute prête n'a pas suffi : l'IA lit plus large. L'IA n'a pas suffi : une personne.
      if (rep.ia) { p.remove(); personne(); return; }
      p.innerHTML = '<button type="button" class="as-fort" data-ia>' + T.iaPlusLoin + '</button><button type="button" data-humain>' + T.personne + "</button>";
      p.querySelector("[data-ia]").onclick = function () { p.remove(); parIA(rep.q); };
      p.querySelector("[data-humain]").onclick = function () { p.remove(); personne(); };
    };
  }
  /** Ni réponse toute prête, ni réponse de l'IA : on le dit, et on passe la main. */
  function sansReponse(texte, q, encore) {
    echanges.push({ q: q, r: texte, rien: true }); memoriser();
    var d = poser('<p class="as-dit">' + texte + '</p><div class="as-btns"><button type="button" class="btn btn-ink" data-humain>' + T.personne + "</button>" + (encore ? '<button type="button" class="btn btn-line" data-encore>' + T.reessayer + "</button>" : "") + "</div>", "as-bot");
    d.querySelector("[data-humain]").onclick = function () { personne(); };
    if (encore) d.querySelector("[data-encore]").onclick = function () { d.remove(); echanges.pop(); parIA(q); };
  }

  function parIA(q) {
    if (occupe) return;
    occupe = true;
    var precedente = echanges.length ? echanges[echanges.length - 1].q : "", attente = poser('<p class="as-attente"><i></i><i></i><i></i>' + T.cherche + "</p>", "as-bot");
    appeler({ action: "question", question: q, avant: precedente !== q ? precedente : "" }).then(function (r) {
      attente.remove();
      if (r.reponse) {
        var rep = { q: q, texte: r.reponse, ia: true, sources: (r.sources || []).map(function (s) { var a = s.adresse.split("#"); return [a[0], s.page, s.phrase || s.partie, a[1]]; }) };
        echanges.push({ q: q, r: r.reponse, s: rep.sources, ia: true }); memoriser();
        montrer(rep);
      } else if (r.inconnu) sansReponse(T.inconnu, q);
      else sansReponse(r.indisponible === "demain" ? T.demain : r.message || T.instant, q, r.indisponible !== "demain");
    }, function () { attente.remove(); sansReponse(navigator.onLine === false ? T.horsligne : T.instant, q, true); }).then(function () { occupe = false; });
  }

  function demander(q) {
    q = String(q || "").replace(/\s+/g, " ").trim().slice(0, 400);
    if (!q || occupe) { champ.focus(); return; }
    var idees = boite.querySelector(".as-idees");
    if (idees) idees.remove();
    boite.querySelector(".as-vider").hidden = false;
    poser("<p>" + txt(q) + "</p>", "as-moi");
    champ.value = ""; ajuster();
    if (SALUT.test(q)) { montrer({ texte: T.bonjour }, true); return; }
    if (MERCI.test(q)) { montrer({ texte: T.ravi }, true); return; }
    if (PERSONNE.test(q) && q.length < 90) { personne(); return; }
    preparer().then(function () {
      var l = R.chercher(Q, q);
      // Une longue question décrit un cas : la réponse toute prête passerait à côté.
      if (!l.length || q.split(" ").length > 16) { parIA(q); return; }
      var f = l[0].f, rep = { q: q, texte: f.r, sources: [f.s], aussi: l.slice(1, 3).filter(function (x) { return x.note > l[0].note * 0.5; }).map(function (x) { return x.f.q; }) };
      echanges.push({ q: q, r: f.r.replace(/\*\*/g, ""), s: [f.s] }); memoriser();
      montrer(rep);
    }, function () { parIA(q); });
  }

  /* ——— Une personne ——— */
  function personne(options) {
    options = options || {};
    var ancien = fil.querySelector(".as-form");
    if (ancien) { ancien.scrollIntoView({ block: "nearest" }); return; }
    var derniere = echanges.length ? echanges[echanges.length - 1].q : "", F = T.f;
    var d = poser('<form class="as-form" novalidate><h3>' + F.titre + "</h3><p>" + F.dit + "</p>" +
      '<label><span>' + F.message + '</span><textarea name="message" rows="3" maxlength="3000"></textarea></label>' +
      '<label><span>' + F.contact + '</span><input name="contact" type="text" autocomplete="email" autocapitalize="none" spellcheck="false" maxlength="200" aria-describedby="as-ca"><small id="as-ca">' + F.contactAide + "</small></label>" +
      '<label><span>' + F.nom + '</span><input name="nom" type="text" autocomplete="name" maxlength="120"></label>' +
      (echanges.length ? '<label class="as-coche"><input type="checkbox" name="joindre" checked><span>' + F.joindre + "</span></label>" : "") +
      '<input class="as-piege" type="text" name="site" tabindex="-1" autocomplete="off" aria-hidden="true">' +
      '<p class="as-erreur" role="alert" hidden></p><button class="btn btn-ink">' + F.envoyer + "</button><small>" + F.garde + '<a href="' + T.confidentialite + '#droits">' + F.droits + '</a>.</small><button type="button" class="as-retour">' + F.retour + "</button></form>", "as-bot");
    var f = d.querySelector("form"), E = f.querySelector(".as-erreur"), debut = Date.now();
    f.message.value = options.message || (options.sujet ? "" : derniere);
    boite.classList.add("as-ecrit");
    if (matchMedia("(pointer: fine)").matches) (f.message.value ? f.contact : f.message).focus();
    function erreur(t, nom) {
      E.textContent = t; E.hidden = false;
      [].forEach.call(f.querySelectorAll("[aria-invalid]"), function (x) { x.removeAttribute("aria-invalid"); });
      var x = f.elements[nom === "courriel" || nom === "telephone" ? "contact" : nom];
      if (x) { x.setAttribute("aria-invalid", "true"); x.focus(); }
    }
    f.querySelector(".as-retour").onclick = function () { boite.classList.remove("as-ecrit"); d.remove(); if (!echanges.length && !fil.querySelector(".as-idees")) accueil(); if (matchMedia("(pointer: fine)").matches) champ.focus(); };
    f.addEventListener("submit", function (e) {
      e.preventDefault();
      var contact = f.contact.value.trim(), b = f.querySelector(".btn");
      if (f.message.value.trim().length < 10) return erreur(F.manqueM, "message");
      if (contact.length < 6) return erreur(F.manqueC, "courriel");
      b.disabled = true; b.textContent = F.envoi; E.hidden = true;
      var corps = { action: "demande", message: f.message.value, nom: f.nom.value, sujet: options.sujet || "autre", commande: options.commande, page: CHEMIN, site: f.site.value, depuis_ms: Date.now() - debut + (echanges.length ? 1500 : 0),
        avant: f.joindre && f.joindre.checked ? echanges.slice(-6).map(function (x) { return { q: x.q, r: x.r }; }) : [] };
      corps[contact.indexOf("@") > 0 ? "courriel" : "telephone"] = contact;
      appeler(corps).then(function (r) {
        if (!r.numero) { b.disabled = false; b.textContent = F.envoyer; erreur(r.message || T.panne, r.champ); return; }
        var l = (lire(localStorage, "ragoria-demandes") || []).slice(-4);
        l.push({ numero: r.numero, jeton: r.jeton, limite: r.limite });
        garder(localStorage, "ragoria-demandes", l);
        boite.classList.remove("as-ecrit");
        d.innerHTML = '<div class="as-recu"><h3>' + ico("i-check") + T.ok + "</h3><dl><dt>" + T.numero + '</dt><dd class="as-num">' + txt(r.numero) + "</dd><dt>" + T.avant + "</dt><dd>" + quand(r.limite) + '</dd></dl><a class="btn btn-line" href="' + suivi(r) + '">' + T.suivre + "</a><small>" + T.copie + "</small></div>";
        fil.scrollTop = d.offsetTop - 12;
      }, function () { b.disabled = false; b.textContent = F.envoyer; erreur(navigator.onLine === false ? T.horsligne : T.panne); });
    });
  }
  function suivi(d) { return T.suite + "#suivi/" + encodeURIComponent(d.numero) + "/" + encodeURIComponent(d.jeton); }
  function quand(iso) {
    var d = new Date(iso), jours = Math.round((new Date(d).setHours(0, 0, 0, 0) - new Date().setHours(0, 0, 0, 0)) / 864e5);
    var heure = EN ? d.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" }) : d.getHours() + " h " + ("0" + d.getMinutes()).slice(-2);
    return (jours === 0 ? T.aujourdhui : jours === 1 ? T.demainA : T.le + " " + d.toLocaleDateString(EN ? "en-GB" : "fr-FR", { day: "numeric", month: "long" }) + (EN ? " at" : " à")) + " " + heure;
  }
  /** L'équipe a-t-elle répondu ? Demandé seulement à l'ouverture, et seulement si une demande attend. */
  function nouvelles() {
    var l = lire(localStorage, "ragoria-demandes") || [], d = l[l.length - 1];
    if (!d || d.lue) return;
    appeler({ action: "suivre", numero: d.numero, jeton: d.jeton }).then(function (r) {
      if (r.etat === "repondue") poser('<p class="as-dit">' + T.repondu + ' <span class="as-num">' + txt(d.numero) + '</span>.</p><div class="as-btns"><a class="btn btn-gold" href="' + suivi(d) + '">' + T.lire + "</a></div>", "as-bot");
      if (r.etat === "close" || r.statut === 404) { d.lue = true; garder(localStorage, "ragoria-demandes", l); }
    }, function () { /* on regardera la prochaine fois */ });
  }

  /* ——— La fenêtre ——— */
  function ajuster() { champ.style.height = "auto"; champ.style.height = Math.min(champ.scrollHeight, 120) + "px"; }
  function accueil() {
    fil.textContent = "";
    poser('<p class="as-dit">' + T.bonjour + "</p>", "as-bot");
    preparer().then(function () {
      if (echanges.length || fil.querySelector(".as-moi, .as-form")) return;
      var cle = Object.keys(Q.idees).filter(function (k) { return k !== "/" && CHEMIN.indexOf(k) === 0; })[0] || "/", d = document.createElement("div");
      d.className = "as-idees"; d.innerHTML = Q.idees[cle].map(puce).join("");
      fil.appendChild(d);
    }, function () { /* sans réseau : le champ reste là */ });
  }
  function construire() {
    var css = document.createElement("link");
    css.rel = "stylesheet"; css.href = lien.getAttribute("data-style");
    boite = document.createElement("dialog");
    boite.className = "as"; boite.setAttribute("aria-labelledby", "as-t");
    boite.innerHTML = '<div class="as-tete"><svg class="as-bulle" viewBox="0 0 48 44" aria-hidden="true"><path class="or" d="M8 7c8-4 25-4 32 0 4 3 4 17 0 21-5 4-13 4-19 4l-9 8 1-9c-8-1-9-20-5-24z"/><path d="M15 15c6-1 12-1 18 0M15 22c4-1 8-1 11 0"/></svg><div><h2 id="as-t">' + T.titre + "</h2><p>" + T.sous + '</p></div><button type="button" class="as-x" aria-label="' + T.fermer + '">×</button></div>' +
      '<div class="as-fil" aria-live="polite" tabindex="-1"></div>' +
      '<form class="as-pied"><div class="as-champ"><textarea rows="1" maxlength="400" enterkeyhint="send" aria-label="' + T.champ + '" placeholder="' + T.champ + '"></textarea><button class="as-go" aria-label="' + T.envoyer + '">' + ico("i-up") + "</button></div><p>" + T.note + ' <a href="' + T.confidentialite + '#assistant">' + T.plus + '</a></p><div class="as-humain"><button type="button" data-personne>' + ico("i-people") + "<span><b>" + T.personne + "</b><small>" + T.sous24 + '</small></span></button><button type="button" class="as-vider" hidden>' + T.effacer + "</button></div></form>";
    document.head.appendChild(css); document.body.appendChild(boite);
    fil = boite.querySelector(".as-fil"); form = boite.querySelector(".as-pied"); champ = form.querySelector("textarea");
    form.addEventListener("submit", function (e) { e.preventDefault(); demander(champ.value); });
    champ.addEventListener("input", ajuster);
    champ.addEventListener("keydown", function (e) { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); demander(champ.value); } });
    boite.querySelector(".as-x").onclick = fermer;
    boite.querySelector("[data-personne]").onclick = function () { personne(); };
    boite.querySelector(".as-vider").onclick = function () { echanges = []; memoriser(); this.hidden = true; boite.classList.remove("as-ecrit"); accueil(); };
    boite.addEventListener("click", function (e) {
      if (e.target === boite) { fermer(); return; } // à côté de la fenêtre, sur téléphone
      var b = e.target.closest("[data-q]"), a = e.target.closest(".as-page");
      if (b) demander(b.getAttribute("data-q"));
      if (a && a.pathname === location.pathname && montrerIci(a)) e.preventDefault();
      // « Suivre ma demande » depuis la page Assistance : la fenêtre ne doit pas cacher ce qu'elle ouvre.
      else if ((a = e.target.closest("a[href*='#']")) && a.pathname === location.pathname && !large()) fermer();
    });
    boite.addEventListener("close", function () { document.documentElement.classList.remove("as-ouvert"); lien.setAttribute("aria-expanded", "false"); if (dernier) dernier.focus({ preventScroll: true }); });
    if (window.visualViewport) { visualViewport.addEventListener("resize", place); visualViewport.addEventListener("scroll", place); }
    echanges = lire(sessionStorage, "ragoria-aide") || [];
    return new Promise(function (ok) { css.onload = css.onerror = ok; setTimeout(ok, 1500); });
  }
  /** Le clavier du téléphone recouvre le bas de l'écran : la fenêtre se range au-dessus. */
  function place() {
    if (!boite.open) return;
    var v = window.visualViewport;
    boite.style.setProperty("--as-h", v.height + "px"); boite.style.setProperty("--as-y", v.offsetTop + "px");
  }
  /** La phrase est sur cette page : on ferme, on la montre et on la surligne. */
  function montrerIci(a) {
    var m = a.querySelector("mark"), cible = null;
    if (!m) return false;
    var phrase = m.textContent.replace(/\s+/g, " ");
    [].forEach.call(document.querySelectorAll("main p, main li, main small, main summary, main span, main td, main b, main dd"), function (el) { if (el.textContent.replace(/\s+/g, " ").indexOf(phrase) >= 0) cible = el; });
    if (!cible) return false;
    if (!large()) fermer();
    for (var pli = cible.closest("details"); pli; pli = pli.parentElement.closest("details")) pli.open = true;
    [].forEach.call(document.querySelectorAll(".as-vu"), function (x) { x.classList.remove("as-vu"); });
    cible.classList.add("as-vu");
    cible.scrollIntoView({ block: "center", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
    return true;
  }
  function large() { return matchMedia("(min-width: 760px)").matches; }
  function fermer() { boite.close(); }
  function ouvrir(options) {
    options = options || {};
    var neuf = !boite, pretes = neuf ? construire() : Promise.resolve();
    dernier = document.activeElement && document.activeElement !== document.body ? document.activeElement : lien;
    return pretes.then(function () {
      if (!boite.open) {
        if (large()) boite.show(); else boite.showModal();
        document.documentElement.classList.add("as-ouvert"); lien.setAttribute("aria-expanded", "true"); ouvertA = ouvertA || Date.now();
      }
      if (neuf) {
        if (echanges.length) {
          fil.textContent = "";
          echanges.forEach(function (x) { poser("<p>" + txt(x.q) + "</p>", "as-moi"); montrer({ texte: x.r, sources: x.s, ia: x.ia }, true); });
          boite.querySelector(".as-vider").hidden = false;
        } else accueil();
        nouvelles();
      }
      place();
      if (options.question) demander(options.question);
      else if (options.personne) personne(options);
      else if (matchMedia("(pointer: fine)").matches) champ.focus();
    });
  }
  window.RagoriaAssistant = { ouvrir: ouvrir };

  lien.setAttribute("role", "button"); lien.setAttribute("aria-expanded", "false"); lien.setAttribute("aria-haspopup", "dialog");
  // Sur ordinateur la fenêtre laisse lire la page : le navigateur ne la ferme pas de lui-même avec Échap.
  document.addEventListener("keydown", function (e) { if (e.key === "Escape" && boite && boite.open && !e.defaultPrevented) fermer(); });
  lien.addEventListener("keydown", function (e) { if (e.key === " ") { e.preventDefault(); lien.click(); } });
  document.addEventListener("click", function (e) {
    if (e.ctrlKey || e.metaKey || e.shiftKey) return;
    var a = e.target.closest("#aide, [data-assistant]");
    if (!a) return;
    e.preventDefault();
    if (a === lien && boite && boite.open) { fermer(); return; }
    ouvrir({ personne: a.getAttribute("data-assistant") === "personne", question: a.getAttribute("data-question"), sujet: a.getAttribute("data-sujet") });
  });
  // En lisant vers le bas, le bouton se fait petit ; en remontant, il reprend son nom.
  var avantY = window.pageYOffset;
  window.addEventListener("scroll", function () {
    var y = window.pageYOffset;
    if (Math.abs(y - avantY) < 12) return;
    lien.classList.toggle("petit", y > avantY && y > 160); avantY = y;
  }, { passive: true });
})();
