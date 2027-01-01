// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
/* L'assistant du site (ADR-0135). À l'arrivée, une carte propose de répondre ; elle se range dès qu'on lit la page. Ouverte en
   entier, elle a deux côtés. Poser une question : une réponse toute prête, trouvée sur l'appareil, sinon une réponse rédigée par
   l'IA ; dans les deux cas la page s'ouvre dans la conversation, à la phrase qui le dit. Écrire à l'équipe : une personne répond
   sous 24 heures, et la demande se suit ici. Sans script, le bouton est un lien vers la page Assistance. */
(function () {
  "use strict";
  var lien = document.getElementById("aide");
  if (!lien || !window.HTMLDialogElement || !window.fetch || !window.Promise) return;
  var racine = document.documentElement, EN = racine.lang === "en", CHEMIN = location.pathname.replace(/^\/en(?=\/)/, ""), H = new Date().getHours(), SOIR = H >= 18 || H < 5;
  var IDEES = (lien.getAttribute("data-idees") || "").split("|").filter(Boolean);
  var T = EN ? {
    salut: SOIR ? "Good evening" : "Hello", bref: "A question?", brefSous: "An answer right away, with proof.", accueil: "Write your question. The answer comes with the page where it is written.",
    titre: "Ragoria assistant", sous: "An AI that shows its sources", sousEquipe: "Reply within 24 hours", fermer: "Close", recommencer: "Start again", onglets: ["Ask a question", "Write to the team"],
    champ: "Your question", envoyer: "Ask", sous24: "Reply within 24 hours", court: "Reply within 24 h", note: ["Write nothing confidential.", "A question with no ready answer goes through an online AI."], plus: "Learn more", confidentialite: "/en/confidentialite/",
    ouvrir: "Open the page", voir: "See it on this page", ia: "Written by an AI from the pages of this site", cherche: "Reading the pages of this site", encore: "Just a moment",
    question: "Does this help?", oui: "Yes", non: "Not yet", ravi: "Good. I am here if another question comes up.", bonjour: "Hello. What would you like to know about Ragoria?", loin: "Look further with the AI", aussi: "See also", achat: "For a purchase already made, the team looks at your order with you.", relais: "The team takes it from here. Write your message, and a person replies within 24 hours.",
    inconnu: "I did not find that on this site. The team can answer you.", demain: "The AI has answered its share of questions for today. The team can answer you.",
    instant: "The AI is not answering right now. Try again in a moment, or write to the team.", horsligne: "There is no connection. Your question is kept here: send it again when you are back online.", reessayer: "Try again",
    f: { titre: "Write to the team", dit: "A person reads your message and replies by ", sujet: "About", message: "Your message", contact: "Your email or WhatsApp number", contactAide: "Add the country code to the number.", commande: "Order number, if you have it", nom: "Your name (optional)", joindre: "Include my conversation with the assistant", envoyer: "Send", envoi: "Sending…",
      garde: "We keep your message and contact details to answer you, for one year after the last exchange. ", droits: "Your rights", manqueM: "Tell us what happens, in one sentence at least.", manqueC: "Leave an email address or a WhatsApp number." },
    sujets: { installation: ["Installing", "What do you see on the screen? Which version of Windows?"], documents: ["My documents", "What type of file, and what does Ragoria show next to its name?"], licence: ["My licence", "What is happening with your licence?"], devis: ["A quote", "How many people, and what kinds of documents?"], autre: ["Something else", "Write it in your own words."],
      reponses: ["An answer", "Which question did you ask, and which answer did you expect?"], connexion: ["My account", "What does Ragoria say when you try to sign in?"], remboursement: ["A refund", "When did you buy, and what went wrong?"], donnees: ["My data", "What would you like to see, correct or delete?"], idee: ["An idea", "What would make your work easier?"] },
    ok: "Your message has been sent", numero: "Number", avant: "Reply by", suivre: "Follow my request", suite: "/en/assistance/", copier: "Copy the link", copie: "Link copied", photo: "A photo of the screen often helps.", photoLien: "Send it by email", objet: "Request ",
    neuve: "Write about something else", repondu: "The team has replied", reponse: "New reply", aujourdhui: "today at", demainA: "tomorrow at", le: "on", panne: "It could not be sent. Try again, or write to read.archicorp@gmail.com.", panneSuivi: "Your request could not be opened. Check your connection, then try again.",
  } : {
    salut: SOIR ? "Bonsoir" : "Bonjour", bref: "Une question ?", brefSous: "Réponse immédiate, preuve à l’appui.", accueil: "Écrivez votre question. La réponse arrive avec la page où c’est écrit.",
    titre: "Assistant Ragoria", sous: "Une IA qui montre ses sources", sousEquipe: "Réponse sous 24 heures", fermer: "Fermer", recommencer: "Recommencer", onglets: ["Poser une question", "Écrire à l’équipe"],
    champ: "Votre question", envoyer: "Demander", sous24: "Réponse sous 24 heures", court: "Réponse sous 24 h", note: ["N’écrivez rien de confidentiel.", "Une question sans réponse toute prête passe par une IA en ligne."], plus: "En savoir plus", confidentialite: "/confidentialite/",
    ouvrir: "Ouvrir la page", voir: "Voir sur cette page", ia: "Rédigé par une IA avec les pages de ce site", cherche: "Je lis les pages du site", encore: "Encore un instant",
    question: "Cela vous aide ?", oui: "Oui", non: "Pas encore", ravi: "Parfait. Je reste là si une autre question vous vient.", bonjour: "Bonjour. Que voulez-vous savoir sur Ragoria ?", loin: "Chercher plus loin avec l’IA", aussi: "Voir aussi", achat: "Pour un achat déjà fait, l’équipe regarde votre commande avec vous.", relais: "L’équipe prend la suite. Écrivez votre message, une personne vous répond sous 24 heures.",
    inconnu: "Je ne l’ai pas trouvé sur ce site. L’équipe peut vous répondre.", demain: "L’IA a répondu à toutes les questions prévues pour aujourd’hui. L’équipe peut vous répondre.",
    instant: "L’IA ne répond pas en ce moment. Réessayez dans un instant, ou écrivez à l’équipe.", horsligne: "Il n’y a pas de connexion. Votre question reste ici : renvoyez-la quand Internet revient.", reessayer: "Réessayer",
    f: { titre: "Écrivez à l’équipe", dit: "Une personne lit votre message et vous répond au plus tard ", sujet: "À propos de", message: "Votre message", contact: "Votre courriel ou votre numéro WhatsApp", contactAide: "Hors du Bénin, ajoutez l’indicatif du pays.", commande: "Numéro de commande, si vous l’avez", nom: "Votre nom (facultatif)", joindre: "Joindre ma conversation avec l’assistant", envoyer: "Envoyer", envoi: "Envoi…",
      garde: "Nous gardons votre message et votre contact pour vous répondre, un an après le dernier échange. ", droits: "Vos droits", manqueM: "Décrivez ce qui vous arrive, en une phrase au moins.", manqueC: "Laissez un courriel ou un numéro WhatsApp." },
    sujets: { installation: ["L’installation", "Que voyez-vous à l’écran ? Sous quelle version de Windows ?"], documents: ["Mes documents", "Quel type de fichier, et que dit Ragoria à côté de son nom ?"], licence: ["Ma licence", "Que se passe-t-il avec votre licence ?"], devis: ["Un devis", "Combien de personnes, et quels types de documents ?"], autre: ["Autre chose", "Écrivez avec vos mots."],
      reponses: ["Une réponse", "Quelle question avez-vous posée, et quelle réponse attendiez-vous ?"], connexion: ["Mon compte", "Que dit Ragoria quand vous essayez de vous connecter ?"], remboursement: ["Un remboursement", "Quand avez-vous acheté, et qu’est-ce qui n’a pas convenu ?"], donnees: ["Mes données", "Que souhaitez-vous consulter, corriger ou supprimer ?"], idee: ["Une idée", "Qu’est-ce qui vous ferait gagner du temps ?"] },
    ok: "Votre message est envoyé", numero: "Numéro", avant: "Réponse au plus tard", suivre: "Suivre ma demande", suite: "/assistance/", copier: "Copier le lien", copie: "Lien copié", photo: "Une photo de l’écran aide souvent à comprendre.", photoLien: "L’envoyer par courriel", objet: "Demande ",
    neuve: "Écrire pour autre chose", repondu: "L’équipe vous a répondu", reponse: "Réponse reçue", aujourdhui: "aujourd’hui à", demainA: "demain à", le: "le", panne: "L’envoi n’a pas marché. Réessayez, ou écrivez à read.archicorp@gmail.com.", panneSuivi: "Votre demande ne s’ouvre pas. Vérifiez votre connexion, puis réessayez.",
  };
  // « Je veux parler à quelqu’un », « un conseiller svp », « rappelez-moi » : on passe la main sans discuter.
  var PERSONNE = EN ? /\b(?:(?:talk|speak|chat|write) (?:to|with)|reach|contact|get (?:a|an|the|some)?)\b.{0,25}\b(?:human|person|agent|someone|advisor|support|team)\b|^(?:an? )?(?:real |live )?(?:human|person|agent|advisor|support)\b.{0,12}$|\bcall me\b/i
    : /(?:parler|discuter|échanger|echanger|joindre|contacter|écrire|ecrire)\b.{0,30}(?:humain|agent|conseill|quelqu['’]un|personne|équipe|equipe|support|service client)|(?:avoir|besoin|voir) (?:d['’]|de |à |a )?(?:une? )?(?:vraie? )?(?:humain|agent|conseill|quelqu['’]un|personne)|^(?:une? )?(?:vraie? )?(?:humain|agent|personne|conseill\S*|service client|assistance)\b.{0,12}$|rappele[rz]?[- ]moi/i;
  // « J’ai payé et je n’ai rien reçu » : aucune page ne peut voir une commande, l'équipe si.
  var ACHAT = EN ? /\b(?:i|we)(?:['’]ve| have)? (?:already )?(?:paid|bought|ordered)\b|\bmy (?:order|payment)\b|\brefund me\b/i : /(?:j['’ ]ai|on a|nous avons) (?:déjà |deja |bien )?(?:pay|achet|command)|(?:mon|notre) paiement|(?:ma|notre) commande|rembourse[rz]?[- ]moi/i;
  var POLI = /^(?:bonjour|bonsoir|salut|coucou|hello|hi|hey|good (?:morning|afternoon|evening))\b[\s.,!?]*|[\s.,!]*\b(?:merci(?: beaucoup| bien| d['’]avance)?|svp|stp|s['’]il (?:vous|te) pla[iî]t|please|thanks?(?: you)?)[\s.,!]*$/gi;
  var SALUT = /^(?:bonjour|bonsoir|salut|coucou|hello|hi|hey|good (?:morning|afternoon|evening))[\s.,!?]*$/i, MERCI = /^(?:merci(?: beaucoup| bien)?|thanks?(?: you)?|ok|d['’]accord|super|parfait|great)[\s.,!?]*$/i;
  // Le R de la marque, et son point qui respire : le même signe sur la carte, la fenêtre et le bouton.
  var MARQUE = '<svg viewBox="8 8 84 84" aria-hidden="true"><g transform="translate(14 0)"><path d="M16 79C15 60 17 40 15 22"/><path d="M15 23c19-5 35 3 32 15-2 11-17 13-30 12"/><path d="M28 50c6 10 13 20 21 29"/></g><circle cx="77" cy="24" r="7.5"/></svg>';
  var TRAIT = '<svg viewBox="0 0 200 20" preserveAspectRatio="none" aria-hidden="true"><path pathLength="1" d="M3 12C46 5 120 3 197 8"/></svg>';
  var boite = null, fil, eq, champ, form, cote = 0, moteur = null, O, R, Q, echanges = [], occupe = false, ferme = false, dernier = null, inertes = [], garde = null, yVu = 0, pages = {}, teinte = document.querySelector('meta[name="theme-color"]');

  function txt(s) { return String(s === null || s === undefined ? "" : s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }
  /** « chez moi ? » ne laisse pas son point d'interrogation seul à la ligne. */
  function lie(s) { return txt(s).replace(/ ([?!:;»])/g, "\u00a0$1").replace(/« /g, "«\u00a0"); }
  function gras(s) { return lie(s).replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>"); }
  function ico(id) { return '<svg class="i" aria-hidden="true"><use href="#' + id + '"/></svg>'; }
  function lire(stock, cle) { try { return JSON.parse(stock.getItem(cle)); } catch (e) { return null; } }
  function garder(stock, cle, v) { try { if (v === null) stock.removeItem(cle); else stock.setItem(cle, JSON.stringify(v)); } catch (e) { /* navigation privée : rien n'est gardé */ } }
  function demandes() { return lire(localStorage, "ragoria-demandes") || []; }
  function large() { return matchMedia("(min-width: 760px)").matches; }
  function fin() { return matchMedia("(pointer: fine)").matches; }
  function calme() { return matchMedia("(prefers-reduced-motion: reduce)").matches || !boite.animate; }
  function enBref() { return Boolean(boite && boite.open && boite.classList.contains("bref")); }

  function script(src) { return new Promise(function (ok, non) { var s = document.createElement("script"); s.src = src; s.onload = ok; s.onerror = function () { s.remove(); non(new Error(src)); }; document.head.appendChild(s); }); }
  function style(src) { return new Promise(function (ok, non) { var l = document.createElement("link"); l.rel = "stylesheet"; l.href = src; l.onload = ok; l.onerror = function () { l.remove(); non(new Error(src)); }; document.head.appendChild(l); }); }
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

  /* ——— La page s'ouvre dans la conversation ——— */
  var BLOC = /^(?:P|LI|DIV|SECTION|ARTICLE|DD|DT|DL|UL|OL|TABLE|TBODY|THEAD|TR|TD|TH|H[1-6]|SUMMARY|DETAILS|FIGURE|FIGCAPTION|BLOCKQUOTE|MAIN|HEADER)$/, SAUTER = /^(?:SCRIPT|STYLE|SVG|BUTTON|FORM|TEMPLATE|VIDEO|INPUT|NOSCRIPT)$/i;
  /** Les lignes d'une page, telles qu'on les lit : { x : texte, h : est-ce un titre }. */
  function lignes(noeud) {
    var sortie = [], x = "";
    function couper(h) { x = x.replace(/[^\S\u00a0\u202f]+/g, " ").trim(); if (/[0-9A-Za-zÀ-ÿ]/.test(x)) sortie.push({ x: x, h: h }); x = ""; }
    (function suivreN(n) {
      if (n.nodeType === 3) { if (/[\wÀ-ÿ.;:?»)$]$/.test(x) && /^[\wÀ-ÿ]/.test(n.data)) x += " "; x += n.data; return; }
      if (n.nodeType !== 1 || SAUTER.test(n.tagName) || n.hidden || n.classList.contains("sr")) return;
      var b = BLOC.test(n.tagName);
      if (b) couper(false);
      for (var c = n.firstChild; c; c = c.nextSibling) suivreN(c);
      if (b) couper(/^(?:H\d|SUMMARY)$/.test(n.tagName));
    })(noeud);
    return sortie;
  }
  function simple(s) { return s.replace(/[\u00a0\u202f]/g, " "); }
  function debut(s, n) { return s.length <= n ? s : s.slice(0, n).replace(/\s+\S*$/, "") + "…"; }
  function bout(s, n) { return s.length <= n ? s : "…" + s.slice(-n).replace(/^\S*\s+/, ""); }
  /** Le passage autour d'une phrase : le titre de la partie, ce qui précède, la phrase, ce qui suit. */
  function autour(doc, phrase, ancre) {
    var p = simple(phrase).replace(/\s+/g, " ").trim(), l, k = -1, i;
    [ancre && doc.getElementById(ancre), doc.querySelector("main")].some(function (zone) {
      if (!zone) return false;
      l = lignes(zone);
      for (i = 0; i < l.length && (k < 0 || l[k].h); i++) if (simple(l[i].x).indexOf(p) >= 0) k = i;
      return k >= 0;
    });
    if (k < 0) return null;
    var x = l[k].x, d = simple(x).indexOf(p), e = { a: bout(x.slice(0, d), 90), d: x.slice(d, d + p.length), b: debut(x.slice(d + p.length), 120) }, avant = l[k - 1], apres = l[k + 1];
    for (i = k - 1; i >= 0 && !l[k].h; i--) if (l[i].h) { e.t = debut(l[i].x, 90); break; }
    if (avant && !avant.h && !l[k].h && e.a.length < 30) e.av = bout(avant.x, 90);
    if (apres && !apres.h && e.b.length < 30) e.ap = debut(apres.x, 120);
    return e;
  }
  /** Lit la page de chaque source. Au-delà d'une seconde, la phrase seule suffit. */
  function ouvrirPages(sources) {
    return Promise.race([new Promise(function (ok) { setTimeout(ok, 1000); }), Promise.all(sources.map(function (s) {
      var chemin = s[0];
      if (!s[2] || s[4] || !/^\/(?:[\w-]+\/)*$/.test(chemin)) return null;
      pages[chemin] = pages[chemin] || fetch(chemin).then(function (r) { if (!r.ok) throw new Error(r.status); return r.text(); }).then(function (h) { return new DOMParser().parseFromString(h, "text/html"); });
      return pages[chemin].then(function (doc) { s[4] = autour(doc, s[2], s[3]); }).catch(function () { delete pages[chemin]; });
    }))]);
  }
  function adresse(s) { return R ? R.adresse(s, "fragmentDirective" in document) : s[0] + (s[3] ? "#" + s[3] : ""); }
  function feuille(s) {
    var e = s[4] || { a: "", d: s[2], b: "" };
    return '<a class="as-page" href="' + txt(adresse(s)) + '"><span class="as-pn">' + ico("i-file") + "<b>" + txt(s[1]) + "</b><i>" + (s[0] === location.pathname ? T.voir : T.ouvrir) + "</i></span>" +
      (s[2] ? '<span class="as-px">' + (e.t ? "<b>" + txt(e.t) + "</b>" : "") + (e.av ? "<span>" + txt(e.av) + "</span>" : "") + "<span>" + txt(e.a) + "<mark>" + txt(e.d) + "</mark>" + txt(e.b) + "</span>" + (e.ap ? "<span>" + txt(e.ap) + "</span>" : "") + "</span>" : "") + "</a>";
  }

  /* ——— Poser une question ——— */
  function poser(html, classe) {
    var d = document.createElement("div");
    d.className = "as-m " + classe;
    d.innerHTML = html;
    fil.appendChild(d);
    // On garde sous les yeux la question et le début de la réponse, pas sa fin.
    var q = fil.querySelectorAll(".as-moi");
    fil.scrollTop = (q.length ? q[q.length - 1] : d).offsetTop - 14;
    return d;
  }
  function memoriser() { garder(sessionStorage, "ragoria-aide", echanges.length ? echanges.slice(-12) : null); boite.querySelector(".as-neuf").hidden = !echanges.length; }
  function rang(q, attribut, sous) { return '<button type="button" ' + (attribut || 'data-q="' + txt(q) + '"') + "><span>" + lie(q) + (sous ? "<small>" + sous + "</small>" : "") + "</span>" + ico("i-arrow") + "</button>"; }
  /** Une réponse : { q, texte, sources: [[chemin, page, phrase, ancre, passage]], ia, aussi } */
  function montrer(rep, relue) {
    var d = poser('<p class="as-dit">' + gras(rep.texte) + "</p>" + (rep.sources || []).map(feuille).join("") + (rep.ia ? '<p class="as-ia">' + T.ia + "</p>" : "") +
      (rep.aussi && rep.aussi.length ? '<p class="as-aussi"><span>' + T.aussi + "</span>" + rep.aussi.map(function (q) { return '<button type="button" data-q="' + txt(q) + '">' + lie(q) + "</button>"; }).join("") + "</p>" : ""), "as-bot" + (relue ? " relue" : ""));
    if (!relue && rep.q) avis(d, rep);
    return d;
  }
  function avis(d, rep) {
    var p = document.createElement("div");
    p.className = "as-avis";
    p.innerHTML = "<span>" + T.question + '</span><button type="button" data-oui>' + T.oui + '</button><button type="button" data-non>' + T.non + "</button>";
    d.appendChild(p);
    p.querySelector("[data-oui]").onclick = function () { p.className = "as-ravi"; p.innerHTML = ico("i-check") + T.ravi; };
    p.querySelector("[data-non]").onclick = function () {
      // Une réponse toute prête n'a pas suffi : l'IA lit plus large. L'IA n'a pas suffi : une personne.
      p.className = "as-suites";
      p.innerHTML = (rep.ia ? "" : rang(T.loin, "data-ia")) + rang(T.onglets[1], "data-equipe", T.sous24);
      if (!rep.ia) p.querySelector("[data-ia]").onclick = function () { p.remove(); parIA(rep.q); };
      p.scrollIntoView({ block: "nearest" });
    };
  }
  /** Ni réponse toute prête, ni réponse de l'IA : on le dit, et on passe la main. */
  function sansReponse(texte, q, encore) {
    echanges.push({ q: q, r: texte, rien: true }); memoriser();
    var d = poser('<p class="as-dit">' + texte + '</p><div class="as-suites">' + rang(T.onglets[1], "data-equipe", T.sous24) + (encore ? rang(T.reessayer, "data-encore") : "") + "</div>", "as-bot");
    if (encore) d.querySelector("[data-encore]").onclick = function () { d.remove(); echanges.pop(); parIA(q); };
  }
  function attendre() {
    var d = poser('<p class="as-lit"><span class="as-lignes" aria-hidden="true"><i></i><i></i><i></i></span><span>' + T.cherche + "</span></p>", "as-bot");
    setTimeout(function () { d.querySelector(".as-lignes + span").textContent = T.encore; }, 6000);
    return d;
  }
  function donner(rep, attente) {
    return ouvrirPages(rep.sources).then(function () { attente.remove(); echanges.push({ q: rep.q, r: rep.texte, s: rep.sources, ia: rep.ia }); memoriser(); montrer(rep); });
  }
  function parIA(q) {
    if (occupe) return;
    occupe = true;
    var precedente = echanges.length ? echanges[echanges.length - 1].q : "", attente = attendre();
    appeler({ action: "question", question: q, avant: precedente !== q ? precedente : "" }).then(function (r) {
      if (r.reponse) return donner({ q: q, texte: r.reponse, ia: true, sources: (r.sources || []).map(function (s) { var a = s.adresse.split("#"); return [a[0], s.page, s.phrase || s.partie, a[1]]; }) }, attente);
      attente.remove();
      if (r.inconnu) sansReponse(T.inconnu, q);
      else sansReponse(r.indisponible === "demain" ? T.demain : r.message || T.instant, q, r.indisponible !== "demain");
    }, function () { attente.remove(); sansReponse(navigator.onLine === false ? T.horsligne : T.instant, q, true); }).then(function () { occupe = false; });
  }
  function demander(q) {
    q = String(q || "").replace(/\s+/g, " ").trim().slice(0, 400);
    if (!q || occupe) { champ.focus(); return; }
    deployer(); tourner(0);
    if (fil.querySelector(".as-accueil")) fil.textContent = "";
    [].forEach.call(fil.querySelectorAll(".as-avis"), function (x) { x.remove(); }); // on a changé de sujet
    poser("<p>" + lie(q) + "</p>", "as-moi");
    champ.value = ""; ajuster();
    if (!fin()) champ.blur(); // le clavier du téléphone cachait la réponse
    if (SALUT.test(q)) { montrer({ texte: T.bonjour }); return; }
    if (MERCI.test(q)) { montrer({ texte: T.ravi }); return; }
    var parler = PERSONNE.test(q) && q.length < 90;
    if (parler || ACHAT.test(q)) {
      echanges.push({ q: q, r: parler ? T.relais : T.achat, rien: !parler }); memoriser();
      var d = poser('<p class="as-dit">' + (parler ? T.relais : T.achat) + '</p><div class="as-suites">' + rang(T.onglets[1], parler ? "data-equipe" : 'data-equipe data-sujet="licence"', T.sous24) + (parler ? "" : rang(T.loin, "data-loin")) + "</div>", "as-bot");
      if (parler) equipe({ neuve: true, vide: true }); else d.querySelector("[data-loin]").onclick = function () { parIA(q); };
      return;
    }
    preparer().then(function () {
      var l = R.chercher(Q, q.replace(POLI, "") || q);
      // Une longue question décrit un cas : la réponse toute prête passerait à côté.
      if (!l.length || q.split(" ").length > 16) { parIA(q); return; }
      occupe = true;
      var f = l[0].f;
      donner({ q: q, texte: f.r, sources: [f.s.slice()], aussi: l.slice(1, 3).filter(function (x) { return x.note > l[0].note * 0.5; }).map(function (x) { return x.f.q; }) }, attendre()).then(function () { occupe = false; });
    }, function () { parIA(q); });
  }

  /* ——— Écrire à l'équipe ——— */
  function equipe(o) {
    o = o || {};
    deployer(); tourner(1);
    var l = demandes();
    if (!o.neuve && !o.sujet && l.length) suivreD(l[l.length - 1]);
    else if (!eq.querySelector(".as-form") || o.sujet) formulaire(o);
  }
  function formulaire(o) {
    var F = T.f, der = echanges[echanges.length - 1], sujets = ["installation", "documents", "licence", "devis", "autre"], choisi = o.sujet || "";
    if (choisi && sujets.indexOf(choisi) < 0) sujets.unshift(choisi);
    eq.innerHTML = '<form class="as-form" novalidate><h3>' + F.titre + "</h3><p>" + F.dit + "<b>" + quand(Date.now() + 864e5) + "</b>.</p>" +
      "<fieldset><legend>" + F.sujet + "</legend>" + sujets.map(function (s) { return '<label><input type="radio" name="sujet" value="' + s + '"' + (s === choisi ? " checked" : "") + "><span>" + T.sujets[s][0] + "</span></label>"; }).join("") + "</fieldset>" +
      '<label class="as-c"><span>' + F.message + '</span><small id="as-am"></small><textarea name="message" rows="4" maxlength="3000" aria-describedby="as-am"></textarea></label>' +
      '<label class="as-c" data-commande hidden><span>' + F.commande + '</span><input name="commande" type="text" autocomplete="off" autocapitalize="none" spellcheck="false" maxlength="40"></label>' +
      '<label class="as-c"><span>' + F.contact + '</span><small id="as-ac">' + F.contactAide + '</small><input name="contact" type="text" autocomplete="email" autocapitalize="none" spellcheck="false" maxlength="200" aria-describedby="as-ac"></label>' +
      '<label class="as-c"><span>' + F.nom + '</span><input name="nom" type="text" autocomplete="name" maxlength="120"></label>' +
      (echanges.length ? '<label class="as-coche"><input type="checkbox" name="joindre" checked><span>' + F.joindre + "</span></label>" : "") +
      '<input class="as-piege" type="text" name="site" tabindex="-1" autocomplete="off" aria-hidden="true">' +
      '<p class="as-erreur" role="alert" hidden></p><button class="btn btn-ink">' + F.envoyer + '</button><small class="as-droits">' + F.garde + '<a href="' + T.confidentialite + '#droits">' + F.droits + "</a>.</small></form>";
    var f = eq.querySelector("form"), E = f.querySelector(".as-erreur"), depuis = Date.now();
    function sujet() { var r = f.querySelector("[name=sujet]:checked"); return r ? r.value : ""; }
    function guider() { var s = sujet(); f.querySelector("#as-am").textContent = T.sujets[s || "autre"][1]; f.querySelector("[data-commande]").hidden = s !== "licence" && s !== "remboursement"; }
    guider();
    if (o.message) f.message.value = o.message;
    else if (der && !o.vide && (der.rien || !o.sujet)) f.message.value = der.q; // ce qui vient d'être écrit n'est pas à redire
    f.querySelector("fieldset").addEventListener("change", guider);
    eq.scrollTop = 0;
    if (fin()) (f.message.value ? f.contact : f.message).focus({ preventScroll: true });
    function erreur(t, nom) {
      E.textContent = t; E.hidden = false;
      [].forEach.call(f.querySelectorAll("[aria-invalid]"), function (x) { x.removeAttribute("aria-invalid"); });
      var x = f.elements[nom === "courriel" || nom === "telephone" ? "contact" : nom];
      if (x && x.focus) { x.setAttribute("aria-invalid", "true"); x.focus(); }
    }
    f.addEventListener("submit", function (e) {
      e.preventDefault();
      var contact = f.contact.value.trim(), b = f.querySelector(".btn");
      if (f.message.value.trim().length < 10) return erreur(F.manqueM, "message");
      if (contact.length < 6) return erreur(F.manqueC, "courriel");
      b.disabled = true; b.textContent = F.envoi; E.hidden = true;
      var corps = { action: "demande", message: f.message.value, nom: f.nom.value, sujet: sujet() || "autre", commande: f.querySelector("[data-commande]").hidden ? undefined : f.commande.value, page: CHEMIN, site: f.site.value, depuis_ms: Date.now() - depuis + (echanges.length ? 1500 : 0),
        avant: f.joindre && f.joindre.checked ? echanges.slice(-6).map(function (x) { return { q: x.q, r: x.r.replace(/\*\*/g, "") }; }) : [] };
      corps[contact.indexOf("@") > 0 ? "courriel" : "telephone"] = contact;
      appeler(corps).then(function (r) {
        if (!r.numero) { b.disabled = false; b.textContent = F.envoyer; erreur(r.message || T.panne, r.champ); return; }
        garder(localStorage, "ragoria-demandes", demandes().slice(-4).concat({ numero: r.numero, jeton: r.jeton, limite: r.limite }));
        recu(r);
      }, function () { b.disabled = false; b.textContent = F.envoyer; erreur(navigator.onLine === false ? T.horsligne : T.panne); });
    });
  }
  function recu(r) {
    var url = location.origin + T.suite + "#suivi/" + encodeURIComponent(r.numero) + "/" + encodeURIComponent(r.jeton);
    eq.innerHTML = '<div class="as-recu" role="status"><span class="as-ok">' + ico("i-check") + "</span><h3>" + T.ok + "</h3><dl><dt>" + T.numero + "</dt><dd>" + txt(r.numero) + "</dd><dt>" + T.avant + "</dt><dd>" + quand(r.limite) + '</dd></dl><div class="as-btns"><button type="button" class="btn btn-ink" data-suivre>' + T.suivre + '</button><button type="button" class="btn btn-line" data-copier>' + T.copier + "</button></div><p>" + T.photo + ' <a href="mailto:read.archicorp@gmail.com?subject=' + encodeURIComponent(T.objet + r.numero) + '">' + T.photoLien + "</a>.</p></div>";
    eq.scrollTop = 0;
    eq.querySelector("[data-suivre]").onclick = function () { suivreD(r); };
    eq.querySelector("[data-copier]").onclick = function () {
      var b = this;
      if (navigator.share && !fin()) { navigator.share({ title: T.objet + r.numero, url: url }).catch(function () { /* fermé sans choisir */ }); return; }
      if (navigator.clipboard) navigator.clipboard.writeText(url).then(function () { b.textContent = T.copie; });
    };
  }
  /** Le suivi est celui de la page Assistance, affiché ici. */
  function suivreD(d) {
    eq.innerHTML = '<div class="as-suivi"></div><div class="as-suites">' + rang(T.neuve, "data-neuve") + "</div>";
    (window.RagoriaSuivi ? Promise.resolve() : Promise.all([script(lien.getAttribute("data-suivi")), style(lien.getAttribute("data-suivi-style"))])).then(function () {
      signaler(false);
      return window.RagoriaSuivi.ouvrir(eq.querySelector(".as-suivi"), d);
    }).catch(function () { eq.querySelector(".as-suivi").innerHTML = '<p class="as-erreur">' + T.panneSuivi + "</p>"; });
  }
  function quand(t) {
    var d = new Date(t), jours = Math.round((new Date(d).setHours(0, 0, 0, 0) - new Date().setHours(0, 0, 0, 0)) / 864e5);
    var heure = EN ? d.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" }) : d.getHours() + " h " + ("0" + d.getMinutes()).slice(-2);
    return (jours === 0 ? T.aujourdhui : jours === 1 ? T.demainA : T.le + " " + d.toLocaleDateString(EN ? "en-GB" : "fr-FR", { day: "numeric", month: "long" }) + (EN ? " at" : " à")) + " " + heure;
  }
  /** L'équipe a-t-elle répondu ? Demandé seulement si une demande attend sur cet appareil. */
  function nouvelles() {
    var l = demandes(), d = l[l.length - 1], vu = lire(sessionStorage, "ragoria-nouvelles");
    if (!d || d.lue || (vu && Date.now() - vu < 12e4)) return;
    garder(sessionStorage, "ragoria-nouvelles", Date.now());
    appeler({ action: "suivre", numero: d.numero, jeton: d.jeton }).then(function (r) {
      if (r.etat === "repondue") signaler(true);
      if (r.etat === "close" || r.statut === 404) { d.lue = true; garder(localStorage, "ragoria-demandes", l); }
    }, function () { /* on regardera à la prochaine page */ });
  }
  function signaler(oui) {
    lien.classList.toggle("nouveau", oui);
    lien.querySelector("span").textContent = oui ? T.reponse : lien.getAttribute("data-nom");
    if (!boite) return;
    boite.classList.toggle("nouveau", oui);
    var r = boite.querySelector(".as-nouvelle");
    if (r) r.remove();
    if (oui && fil.querySelector(".as-idees")) fil.querySelector(".as-idees").insertAdjacentHTML("afterbegin", rang(T.repondu, 'data-equipe class="as-nouvelle"'));
  }

  /* ——— La fenêtre ——— */
  function ajuster() { champ.style.height = "auto"; champ.style.height = Math.min(champ.scrollHeight, 120) + "px"; }
  function accueil() {
    fil.innerHTML = '<div class="as-accueil"><h3>' + T.salut + ".</h3><p>" + T.accueil + '</p></div><div class="as-idees">' + IDEES.map(function (q) { return rang(q); }).join("") + "</div>";
    if (lien.classList.contains("nouveau")) signaler(true);
  }
  function entete() {
    boite.querySelector(".as-qui h2").innerHTML = enBref() ? T.salut + '. <span class="as-souligne">' + T.bref + TRAIT + "</span>" : T.titre;
    boite.querySelector(".as-qui p").textContent = enBref() ? T.brefSous : cote ? T.sousEquipe : T.sous;
  }
  /** D'un côté à l'autre : poser une question (0), écrire à l'équipe (1). */
  function tourner(n) {
    cote = n;
    [].forEach.call(boite.querySelectorAll("[role=tab]"), function (b, i) { b.setAttribute("aria-selected", String(i === n)); b.tabIndex = i === n ? 0 : -1; });
    fil.hidden = form.hidden = n !== 0; eq.hidden = n !== 1;
    entete();
  }
  function construire() {
    boite = document.createElement("dialog");
    boite.className = "as"; boite.setAttribute("aria-label", T.titre);
    boite.innerHTML = '<div class="as-tete"><span class="as-r">' + MARQUE + '</span><div class="as-qui"><h2></h2><p></p></div><button type="button" class="as-neuf" aria-label="' + T.recommencer + '" title="' + T.recommencer + '" hidden><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M19.5 12a7.5 7.5 0 1 1-2.3-5.4M17.6 3v4h-4"/></svg></button><button type="button" class="as-x" aria-label="' + T.fermer + '"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18"/></svg></button></div>' +
      '<div class="as-onglets" role="tablist">' + T.onglets.map(function (t, i) { return '<button type="button" role="tab" id="as-o' + i + '" aria-controls="as-p' + i + '">' + t + "</button>"; }).join("") + "</div>" +
      '<div class="as-fil" id="as-p0" role="tabpanel" aria-labelledby="as-o0" aria-live="polite" tabindex="-1"></div><div class="as-equipe" id="as-p1" role="tabpanel" aria-labelledby="as-o1" tabindex="-1" hidden></div>' +
      '<form class="as-pied"><div class="as-champ"><textarea rows="1" maxlength="400" enterkeyhint="send" aria-label="' + T.champ + '" placeholder="' + T.champ + '"></textarea><button class="as-go" aria-label="' + T.envoyer + '">' + ico("i-up") + '</button></div><button type="button" class="as-vers" data-equipe>' + ico("i-people") + "<span>" + T.onglets[1] + "<small>" + T.court + "</small></span>" + ico("i-arrow") + "</button><p>" + T.note[0] + " <span>" + T.note[1] + '</span> <a href="' + T.confidentialite + '#assistant">' + T.plus + "</a></p></form>";
    var pret = style(lien.getAttribute("data-style"));
    document.body.appendChild(boite);
    fil = boite.querySelector(".as-fil"); eq = boite.querySelector(".as-equipe"); form = boite.querySelector(".as-pied"); champ = form.querySelector("textarea");
    form.addEventListener("submit", function (e) { e.preventDefault(); demander(champ.value); });
    champ.addEventListener("input", ajuster);
    champ.addEventListener("keydown", function (e) { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); demander(champ.value); } });
    // Sur téléphone, écrire ouvre la fenêtre entière : le clavier laisserait trop peu de place à la carte.
    champ.addEventListener("focus", function () { if (!large()) deployer(); });
    boite.querySelector(".as-x").onclick = function () { fermer(); };
    boite.querySelector(".as-neuf").onclick = function () { echanges = []; memoriser(); accueil(); tourner(0); if (fin()) champ.focus(); };
    boite.querySelector(".as-onglets").addEventListener("keydown", function (e) { if (e.key === "ArrowLeft" || e.key === "ArrowRight") { if (cote) tourner(0); else equipe(); boite.querySelector("#as-o" + cote).focus(); } });
    boite.addEventListener("click", function (e) {
      var b = e.target.closest("button, a");
      if (!b) return;
      if (b.hasAttribute("data-q")) demander(b.getAttribute("data-q"));
      else if (b.hasAttribute("data-equipe") || b.id === "as-o1") equipe({ sujet: b.getAttribute("data-sujet"), neuve: Boolean(b.closest(".as-suites")) });
      else if (b.hasAttribute("data-neuve")) formulaire({});
      else if (b.id === "as-o0") { tourner(0); if (fin()) champ.focus(); }
      else if (b.classList.contains("as-page") && b.pathname === location.pathname && montrerIci(b)) e.preventDefault();
    });
    window.addEventListener("resize", cadrer);
    if (window.visualViewport) { visualViewport.addEventListener("resize", place); visualViewport.addEventListener("scroll", place); }
    echanges = lire(sessionStorage, "ragoria-aide") || [];
    tourner(0);
    if (echanges.length) echanges.forEach(function (x) { poser("<p>" + lie(x.q) + "</p>", "as-moi"); montrer({ texte: x.r, sources: x.s, ia: x.ia }, true); }); else accueil();
    boite.querySelector(".as-neuf").hidden = !echanges.length;
    return pret;
  }
  /** Le clavier du téléphone recouvre le bas de l'écran : la fenêtre se range au-dessus. */
  function place() {
    var v = window.visualViewport;
    if (v && boite.open) { boite.style.setProperty("--as-h", v.height + "px"); boite.style.setProperty("--as-y", v.offsetTop + "px"); }
  }
  /** Sur téléphone, la fenêtre entière occupe l'écran : le reste de la page attend, et « Retour » la ferme. */
  function cadrer() {
    var plein = boite.open && !enBref() && !large();
    if (plein && !inertes.length) {
      inertes = [].filter.call(document.body.children, function (x) { return x !== boite && !x.inert; });
      inertes.forEach(function (x) { x.inert = true; });
      boite.setAttribute("aria-modal", "true");
      if (teinte) teinte.content = "#111113";
      if (window.CloseWatcher && !garde) try { garde = new CloseWatcher(); garde.onclose = function () { garde = null; fermer(); }; } catch (e) { garde = null; }
    } else if (!plein && inertes.length) {
      inertes.forEach(function (x) { x.inert = false; });
      inertes = []; boite.removeAttribute("aria-modal");
      if (teinte) teinte.content = "#ffffff";
      if (garde) { garde.destroy(); garde = null; }
    }
    place();
  }
  /** De la carte d'accueil, ou du bouton, à la fenêtre entière. */
  function deployer(sansGeste) {
    var bref = enBref(), r = bref ? boite.getBoundingClientRect() : null, n;
    if (boite.open && !bref) return;
    boite.classList.remove("bref"); racine.classList.remove("as-carte"); racine.classList.add("as-ouvert");
    boite.setAttribute("open", "");
    entete(); cadrer();
    lien.setAttribute("aria-expanded", "true");
    garder(sessionStorage, "ragoria-fenetre", 1);
    if (bref) libre();
    if (sansGeste || calme()) return;
    n = boite.getBoundingClientRect();
    boite.animate(r && large() ? [{ height: r.height + "px", width: r.width + "px" }, { height: n.height + "px", width: n.width + "px" }] : [{ opacity: 0, transform: "translateY(26px)" }, { opacity: 1, transform: "none" }], { duration: 300, easing: "cubic-bezier(.2, .7, .2, 1)" });
  }
  function libre() { document.dispatchEvent(new Event("ragoria:libre")); } // l'essai de l'accueil peut se montrer
  function fermer(seule) {
    if (!boite || !boite.open || ferme) return;
    var bref = enBref(), dedans = boite.contains(document.activeElement);
    function finir() {
      ferme = false;
      boite.removeAttribute("open"); boite.classList.remove("bref"); racine.classList.remove("as-ouvert", "as-carte");
      cadrer(); lien.setAttribute("aria-expanded", "false"); garder(sessionStorage, "ragoria-fenetre", null);
      if (dedans && !seule) (dernier && dernier.isConnected ? dernier : lien).focus({ preventScroll: true });
      if (bref) libre();
    }
    if (calme()) { finir(); return; }
    ferme = true;
    boite.animate([{ opacity: 1, transform: "none" }, { opacity: 0, transform: "translateY(18px) scale(.97)" }], { duration: 170, easing: "ease-in", fill: "forwards" }).onfinish = function () { finir(); this.cancel(); };
  }
  /** Surligne une phrase dans la page, même à cheval sur plusieurs balises. Rend le premier passage surligné. */
  function surligner(el, phrase) {
    var noeuds = [], t = "", w = document.createTreeWalker(el, NodeFilter.SHOW_TEXT), n, premier = null;
    [].forEach.call(document.querySelectorAll("mark.as-vu"), function (x) { var p = x.parentNode; while (x.firstChild) p.insertBefore(x.firstChild, x); p.removeChild(x); p.normalize(); });
    while ((n = w.nextNode())) { noeuds.push([n, t.length]); t += n.data; }
    var m = new RegExp(phrase.replace(/[.*+?^${}()|[\]\\]/g, "\\$&").split(" ").join("\\s*")).exec(t);
    if (!m) return null;
    noeuds.forEach(function (x) {
      var a = Math.max(m.index - x[1], 0), b = Math.min(m.index + m[0].length - x[1], x[0].data.length), r, k;
      if (b <= a || !x[0].data.slice(a, b).trim()) return;
      r = document.createRange(); r.setStart(x[0], a); r.setEnd(x[0], b);
      k = document.createElement("mark"); k.className = "as-vu"; r.surroundContents(k);
      premier = premier || k;
    });
    return premier;
  }
  /** La phrase est sur cette page : on la montre et on la surligne. Sur ordinateur, la conversation reste ouverte à côté. */
  function montrerIci(a) {
    var m = a.querySelector("mark"), cible = null;
    if (!m) return false;
    var phrase = simple(m.textContent).replace(/\s+/g, " ");
    [].forEach.call(document.querySelectorAll("main p, main li, main small, main summary, main span, main td, main b, main dd, main h2, main h3"), function (el) { if (simple(el.textContent).replace(/\s+/g, " ").indexOf(phrase) >= 0) cible = el; });
    if (!cible) return false;
    if (!large()) fermer(true);
    for (var pli = cible.closest("details"); pli; pli = pli.parentElement.closest("details")) pli.open = true;
    (surligner(cible, phrase) || cible).scrollIntoView({ block: "center", behavior: calme() ? "auto" : "smooth" });
    return true;
  }
  var pret = null;
  function ouvrir(o) {
    o = o || {};
    if (!o.bref && !o.reprise) dernier = document.activeElement && document.activeElement !== document.body ? document.activeElement : lien;
    lien.setAttribute("aria-busy", "true");
    return (pret = pret || construire()).then(function () {
      lien.removeAttribute("aria-busy");
      if (o.bref) {
        if (boite.open) return;
        boite.classList.add("bref"); boite.setAttribute("open", ""); yVu = window.pageYOffset; entete();
        // La première réponse doit venir tout de suite : on la prépare, sauf si la connexion est comptée ou très lente.
        var c = navigator.connection || {};
        if (!c.saveData && !/2g/.test(c.effectiveType || "")) setTimeout(function () { preparer().catch(function () { /* on réessaiera à la question */ }); }, 2500);
        return;
      }
      deployer(o.reprise);
      if (o.question) demander(o.question);
      else if (o.personne) equipe(o);
      else if (!o.reprise && !cote && fin()) champ.focus();
    }, function () {
      // Sa mise en page ne s'est pas chargée : à l'arrivée, le bouton suffit ; sur un clic, la page Assistance prend le relais.
      boite.remove(); boite = pret = null; lien.removeAttribute("aria-busy"); racine.classList.remove("as-carte"); libre();
      if (!o.bref && !o.reprise) location.assign(lien.href);
    });
  }
  window.RagoriaAssistant = { ouvrir: ouvrir };

  lien.setAttribute("role", "button"); lien.setAttribute("aria-expanded", "false"); lien.setAttribute("aria-haspopup", "dialog"); lien.setAttribute("data-nom", lien.querySelector("span").textContent);
  document.addEventListener("keydown", function (e) { if (e.key === "Escape" && boite && boite.open && !e.defaultPrevented && !document.querySelector("dialog[open]:not(.as)")) fermer(); });
  lien.addEventListener("keydown", function (e) { if (e.key === " ") { e.preventDefault(); lien.click(); } });
  document.addEventListener("click", function (e) {
    if (e.ctrlKey || e.metaKey || e.shiftKey) return;
    var a = e.target.closest("#aide, [data-assistant]");
    if (a) {
      e.preventDefault();
      ouvrir({ personne: a.getAttribute("data-assistant") === "personne" || (a === lien && a.classList.contains("nouveau")), question: a.getAttribute("data-question"), sujet: a.getAttribute("data-sujet"), message: a.getAttribute("data-message") });
    } else if (enBref() && !boite.contains(e.target)) fermer(true); // on se sert de la page : la carte s'écarte
  });
  // Au clavier, la carte ne doit jamais cacher ce qu'on atteint.
  document.addEventListener("focusin", function (e) {
    if (!enBref() || boite.contains(e.target)) return;
    var a = e.target.getBoundingClientRect(), b = boite.getBoundingClientRect();
    if (a.right > b.left && a.left < b.right && a.bottom > b.top && a.top < b.bottom) fermer(true);
  });
  // La carte se range dès qu'on lit la page. Le bouton se fait petit en descendant, et reprend son nom en remontant.
  var avantY = window.pageYOffset;
  window.addEventListener("scroll", function () {
    var y = window.pageYOffset;
    if (enBref() && Math.abs(y - yVu) > 70 && !boite.contains(document.activeElement)) fermer(true);
    if (Math.abs(y - avantY) < 12) return;
    lien.classList.toggle("petit", y > avantY && y > 160 && !lien.classList.contains("nouveau")); avantY = y;
  }, { passive: true });

  /* ——— L'arrivée : une fois par visite, et jamais devant une page déjà commencée, un achat ou une demande qu'on suit ——— */
  function accueillir() {
    nouvelles();
    if (large() && lire(sessionStorage, "ragoria-fenetre")) { ouvrir({ reprise: true }); return; }
    if (lire(sessionStorage, "ragoria-vu") || CHEMIN.indexOf("/acheter/") === 0 || /[?&](?:demander|commande)=|#suivi\//.test(location.href) || window.pageYOffset > 200 || window.innerHeight < 520) return;
    racine.classList.add("as-carte");
    (window.RagoriaApresOuverture || function (f) { f(); })(function () {
      setTimeout(function () {
        if ((boite && boite.open) || window.pageYOffset > 200 || document.querySelector("dialog[open]")) { racine.classList.remove("as-carte"); libre(); return; }
        garder(sessionStorage, "ragoria-vu", 1);
        ouvrir({ bref: true });
      }, 450);
    });
  }
  accueillir();
})();
