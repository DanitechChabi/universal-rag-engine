// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
/* L'assistante du site (ADR-0135). À l'arrivée, une carte la présente et propose de répondre ; elle se range dès qu'on lit la page.
   Ouverte en entier, elle a deux côtés. Poser une question : une réponse toute prête, trouvée sur l'appareil, sinon une réponse
   rédigée par l'IA ; dans les deux cas la page s'ouvre dans la conversation, à la phrase qui le dit. Écrire à l'équipe : une personne
   répond sous 24 heures, et la demande se suit ici. Son visage et sa voix sont dans dossi.js, son conseil de vente dans conseil.js
   (ADR-0139). Sans script, le bouton est un lien vers la page Assistance. */
(function () {
  "use strict";
  var lien = document.getElementById("aide");
  if (!lien || !window.HTMLDialogElement || !window.fetch || !window.Promise) return;
  var racine = document.documentElement, EN = racine.lang === "en", CHEMIN = location.pathname.replace(/^\/en(?=\/)/, ""), H = new Date().getHours(), SOIR = H >= 18 || H < 5;
  var IDEES = (lien.getAttribute("data-idees") || "").split("|").filter(Boolean), NOM = lien.getAttribute("data-prenom") || "Dossi", VENTE = lien.hasAttribute("data-vente"), PRIX = Number(lien.getAttribute("data-prix")) || 12000, LANGUE = EN ? "en" : "fr";
  var T = EN ? {
    salut: SOIR ? "Good evening," : "Hello,", je: "I am ", accueil: "What would you like to do? Write it in your own words. I answer with the page where it is written.",
    sous: "Ragoria’s AI assistant", sousEquipe: "The team replies within 24 hours", conseil: "Which plan for me?", conseilSous: "Four questions, and your exact price", questions: "Or ask me anything",
    quatre: "Four questions, and I give you the plan and the exact price.", ecouter: "Listen to the answer", taire: "Stop reading", fermer: "Close", recommencer: "Start again", onglets: ["Ask a question", "Write to the team"],
    champ: "Your question", envoyer: "Ask", sous24: "Reply within 24 hours", court: "Reply within 24 h", note: ["Write nothing confidential.", "A question with no ready answer goes through an online AI."], plus: "Learn more", confidentialite: "/en/confidentialite/",
    ouvrir: "Open the page", voir: "See it on this page", ia: "Written by an AI from the pages of this site", cherche: "Reading the pages of this site", encore: "Just a moment",
    question: "Does this help?", oui: "Yes", non: "Not yet", ravi: "Good. I am here if another question comes up.", bonjour: "Hello. What would you like to know about Ragoria?", loin: "Look further with the AI", aussi: "See also", proche: "Perhaps you are looking for", achat: "For a purchase already made, the team looks at your order with you.", relais: "The team takes it from here. Write your message, and a person replies within 24 hours.",
    inconnu: "I did not find that on this site. The team can answer you.", demain: "The AI has answered its share of questions for today. The team can answer you.",
    instant: "The AI is not answering right now. Try again in a moment, or write to the team.", horsligne: "There is no connection. Your question is kept here: send it again when you are back online.", reessayer: "Try again",
    f: { titre: "Write to the team", dit: "A person reads your message and replies by ", sujet: "About", message: "Your message", contact: "Your email or WhatsApp number", contactAide: "Add the country code to the number.", commande: "Order number, if you have it", organisation: "Name of your organisation, for the quote", devisPour: "Quote made out to: ", nom: "Your name (optional)", joindre: "Include my conversation with " + NOM, envoyer: "Send", envoi: "Sending…",
      garde: "We keep your message and contact details to answer you, for one year after the last exchange. ", droits: "Your rights", manqueM: "Tell us what happens, in one sentence at least.", manqueC: "Leave an email address or a WhatsApp number." },
    sujets: { installation: ["Installing", "What do you see on the screen? Which version of Windows?"], documents: ["My documents", "What type of file, and what does Ragoria show next to its name?"], licence: ["My licence", "What is happening with your licence?"], devis: ["A quote", "How many people, and what kinds of documents?"], autre: ["Something else", "Write it in your own words."],
      reponses: ["An answer", "Which question did you ask, and which answer did you expect?"], connexion: ["My account", "What does Ragoria say when you try to sign in?"], remboursement: ["A refund", "When did you buy, and what went wrong?"], donnees: ["My data", "What would you like to see, correct or delete?"], idee: ["An idea", "What would make your work easier?"] },
    ok: "Your message has been sent", numero: "Number", avant: "Reply by", suivre: "Follow my request", suite: "/en/assistance/", copier: "Copy the link", copie: "Link copied", photo: "A photo of the screen often helps.", photoLien: "Send it by email", objet: "Request ",
    neuve: "Write about something else", repondu: "The team has replied", reponse: "New reply", aujourdhui: "today at", demainA: "tomorrow at", le: "on", panne: "It could not be sent. Try again, or write to read.archicorp@gmail.com.", panneSuivi: "Your request could not be opened. Check your connection, then try again.",
  } : {
    salut: SOIR ? "Bonsoir," : "Bonjour,", je: "je suis ", accueil: "Que voulez-vous faire ? Écrivez-le avec vos mots. Je vous réponds avec la page où c’est écrit.",
    sous: "Assistante IA de Ragoria", sousEquipe: "L’équipe répond sous 24 heures", conseil: "Quelle formule pour moi ?", conseilSous: "Quatre questions, et votre prix exact", questions: "Ou posez-moi une question",
    quatre: "Quatre questions, et je vous donne la formule et le prix exact.", ecouter: "Écouter la réponse", taire: "Arrêter la lecture", fermer: "Fermer", recommencer: "Recommencer", onglets: ["Poser une question", "Écrire à l’équipe"],
    champ: "Votre question", envoyer: "Demander", sous24: "Réponse sous 24 heures", court: "Réponse sous 24 h", note: ["N’écrivez rien de confidentiel.", "Une question sans réponse toute prête passe par une IA en ligne."], plus: "En savoir plus", confidentialite: "/confidentialite/",
    ouvrir: "Ouvrir la page", voir: "Voir sur cette page", ia: "Rédigé par une IA avec les pages de ce site", cherche: "Je lis les pages du site", encore: "Encore un instant",
    question: "Cela vous aide ?", oui: "Oui", non: "Pas encore", ravi: "Parfait. Je reste là si une autre question vous vient.", bonjour: "Bonjour. Que voulez-vous savoir sur Ragoria ?", loin: "Chercher plus loin avec l’IA", aussi: "Voir aussi", proche: "Vous cherchez peut-être", achat: "Pour un achat déjà fait, l’équipe regarde votre commande avec vous.", relais: "L’équipe prend la suite. Écrivez votre message, une personne vous répond sous 24 heures.",
    inconnu: "Je ne l’ai pas trouvé sur ce site. L’équipe peut vous répondre.", demain: "L’IA a répondu à toutes les questions prévues pour aujourd’hui. L’équipe peut vous répondre.",
    instant: "L’IA ne répond pas en ce moment. Réessayez dans un instant, ou écrivez à l’équipe.", horsligne: "Il n’y a pas de connexion. Votre question reste ici : renvoyez-la quand Internet revient.", reessayer: "Réessayer",
    f: { titre: "Écrivez à l’équipe", dit: "Une personne lit votre message et vous répond au plus tard ", sujet: "À propos de", message: "Votre message", contact: "Votre courriel ou votre numéro WhatsApp", contactAide: "Hors du Bénin, ajoutez l’indicatif du pays.", commande: "Numéro de commande, si vous l’avez", organisation: "Nom de votre organisation, pour le devis", devisPour: "Devis au nom de : ", nom: "Votre nom (facultatif)", joindre: "Joindre ma conversation avec " + NOM, envoyer: "Envoyer", envoi: "Envoi…",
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
  var ACHAT = EN ? /\b(?:i|we)(?:['’]ve| have)? (?:already )?(?:paid|bought|ordered)\b|\bmy (?:order|payment)\b|\brefund me\b|\b(?:not|never|n['’]t) (?:yet )?(?:received?|got|get) (?:my|the) /i : /(?:j['’ ]ai|on a|nous avons) (?:déjà |deja |bien )?(?:pay|achet|command)|(?:mon|notre) paiement|(?:ma|notre) commande|rembourse[rz]?[- ]moi|pas (?:encore |toujours )?re[cç]u (?:ma|mon|la|le) /i;
  var POLI = /^(?:bonjour|bonsoir|salut|coucou|hello|hi|hey|good (?:morning|afternoon|evening))\b[\s.,!?]*|[\s.,!]*\b(?:merci(?: beaucoup| bien| d['’]avance)?|svp|stp|s['’]il (?:vous|te) pla[iî]t|please|thanks?(?: you)?)[\s.,!]*$/gi;
  var SALUT = /^(?:bonjour|bonsoir|salut|coucou|hello|hi|hey|good (?:morning|afternoon|evening))[\s.,!?]*$/i, MERCI = /^(?:merci(?: beaucoup| bien)?|thanks?(?: you)?|ok|d['’]accord|super|parfait|great)[\s.,!?]*$/i;
  // « Nous sommes 12, combien ? », « quelle formule ? » : peut-être une question pour conseil.js, qui tranche.
  var VEND = EN ? /\d|price|cost|pay|plan|licen[cs]e|quote|recommend|advise|how much/i : /\d|prix|co[uû]t|combien|tarif|licence|devis|formule|forfait|conseill|recommand|abonnement|budget/i;
  var TRAIT = '<svg viewBox="0 0 200 20" preserveAspectRatio="none" aria-hidden="true"><path pathLength="1" d="M3 12C46 5 120 3 197 8"/></svg>';
  var boite = null, fil, eq, champ, form, elle = null, lue = null, propose = false, cote = 0, moteur = null, O, R, Q, echanges = [], occupe = false, ferme = false, dernier = null, inertes = [], garde = null, yVu = 0, pages = {}, teinte = document.querySelector('meta[name="theme-color"]');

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
  function conseiller() { return window.RagoriaConseil ? Promise.resolve() : script(lien.getAttribute("data-conseil")); }
  /** Son geste dans l'en-tête, puis celui qui suit. */
  function geste(nom, puis, ms) { if (elle) elle.geste(nom, puis, ms); }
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
    var aussi = (rep.aussi || []).map(function (q) { return '<button type="button" data-q="' + txt(q) + '">' + lie(q) + "</button>"; });
    if (rep.vend) aussi.unshift('<button type="button" class="as-vend" data-conseil>' + lie(T.conseil) + "</button>");
    var d = poser('<p class="as-dit">' + gras(rep.texte) + "</p>" + (rep.sources || []).map(feuille).join("") + (rep.ia ? '<p class="as-ia">' + T.ia + "</p>" : "") +
      (aussi.length ? '<p class="as-aussi"><span>' + T.aussi + "</span>" + aussi.join("") + "</p>" : ""), "as-bot" + (relue ? " relue" : ""));
    if (!relue) { geste("accueille", "repos", 1900); if (elle) elle.dit(Math.min(1500, 260 + rep.texte.length * 9)); if (rep.q) avis(d, rep); }
    return d;
  }
  /** Le haut-parleur d'une réponse : Dossi la lit avec la voix de l'appareil, s'il en a une dans cette langue. */
  function parleur(hote, texte) {
    var D = window.RagoriaDossi, b;
    if (!D || !elle || !D.voix(LANGUE)) return;
    b = document.createElement("button");
    b.type = "button"; b.className = "as-voix"; hote.appendChild(b);
    function etat(oui) { b.setAttribute("aria-pressed", String(oui)); b.setAttribute("aria-label", oui ? T.taire : T.ecouter); b.title = oui ? T.taire : T.ecouter; b.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 9.500v5h3.500L12.500 19V5L7.500 9.500z"/>' + (oui ? '<path d="M17 9.500v5M20.500 9.500v5"/>' : '<path d="M16 9a4.300 4.300 0 0 1 0 6M18.800 6.300a8 8 0 0 1 0 11.400"/>') + "</svg>"; }
    etat(false);
    b.onclick = function () {
      if (lue === b) { taire(); return; }
      taire(); lue = b; etat(true); b.finir = function () { lue = null; etat(false); geste("repos"); };
      elle.geste("accueille"); D.parler(elle, texte, LANGUE, function () { if (lue === b) b.finir(); });
    };
  }
  function taire() { if (lue) { window.RagoriaDossi.taire(); lue.finir(); } }
  function avis(d, rep) {
    var p = document.createElement("div");
    p.className = "as-avis";
    p.innerHTML = "<span>" + T.question + '</span><button type="button" data-oui>' + T.oui + '</button><button type="button" data-non>' + T.non + "</button>";
    d.appendChild(p);
    parleur(p, rep.texte);
    p.querySelector("[data-oui]").onclick = function () { geste("ravie", "repos", 1500); p.className = "as-ravi"; p.innerHTML = ico("i-check") + T.ravi; };
    p.querySelector("[data-non]").onclick = function () {
      // Une réponse toute prête n'a pas suffi : l'IA lit plus large. L'IA n'a pas suffi : une personne.
      p.className = "as-suites";
      p.innerHTML = (rep.ia ? "" : rang(T.loin, "data-ia")) + rang(T.onglets[1], "data-equipe", T.sous24);
      if (!rep.ia) p.querySelector("[data-ia]").onclick = function () { p.remove(); parIA(rep.q); };
      p.scrollIntoView({ block: "nearest" });
    };
  }
  /** Ni réponse toute prête, ni réponse de l'IA : on le dit, on propose ce qui s'en approche, et on passe la main. */
  function sansReponse(texte, q, encore, proches) {
    echanges.push({ q: q, r: texte, rien: true }); memoriser(); geste("desolee", "repos", 2600);
    var d = poser('<p class="as-dit">' + texte + '</p><div class="as-suites">' + rang(T.onglets[1], "data-equipe", T.sous24) + (encore ? rang(T.reessayer, "data-encore") : "") + "</div>" +
      (proches && proches.length ? '<p class="as-aussi"><span>' + T.proche + "</span>" + proches.map(function (x) { return '<button type="button" data-q="' + txt(x) + '">' + lie(x) + "</button>"; }).join("") + "</p>" : ""), "as-bot");
    if (encore) d.querySelector("[data-encore]").onclick = function () { d.remove(); echanges.pop(); parIA(q, proches); };
  }
  /** Pendant qu'elle cherche, on la voit lire. */
  function attendre() {
    var D = window.RagoriaDossi, d = poser('<p class="as-lit"><span class="' + (D ? "as-elle" : "as-lignes") + '" aria-hidden="true">' + (D ? "" : "<i></i><i></i><i></i>") + "</span><span>" + T.cherche + "</span></p>", "as-bot");
    if (D) D.poser(d.querySelector(".as-elle"), { langue: LANGUE, nom: NOM }).geste("cherche");
    setTimeout(function () { d.querySelector(".as-lit span + span").textContent = T.encore; }, 6000);
    return d;
  }
  function donner(rep, attente) {
    return ouvrirPages(rep.sources).then(function () {
      attente.remove(); echanges.push({ q: rep.q, r: rep.texte, s: rep.sources, ia: rep.ia }); memoriser();
      // Une bonne vendeuse propose une fois, au bon moment : quand on parle de prix, ou après deux réponses. Jamais sur une panne.
      if (VENTE && !propose && ((rep.sources[0] || [])[0] === (EN ? "/en/tarifs/" : "/tarifs/") || echanges.length > 2)) rep.vend = propose = true;
      montrer(rep);
    });
  }
  function parIA(q, proches) {
    if (occupe) return;
    occupe = true;
    var precedente = echanges.length ? echanges[echanges.length - 1].q : "", attente = attendre();
    appeler({ action: "question", question: q, avant: precedente !== q ? precedente : "" }).then(function (r) {
      if (r.reponse) return donner({ q: q, texte: r.reponse, ia: true, sources: (r.sources || []).map(function (s) { var a = s.adresse.split("#"); return [a[0], s.page, s.phrase || s.partie, a[1]]; }) }, attente);
      attente.remove();
      if (r.inconnu) sansReponse(T.inconnu, q, false, proches);
      else sansReponse(r.indisponible === "demain" ? T.demain : r.message || T.instant, q, r.indisponible !== "demain", proches);
    }, function () { attente.remove(); sansReponse(navigator.onLine === false ? T.horsligne : T.instant, q, true, proches); }).then(function () { occupe = false; });
  }
  /** Ce que le visiteur vient de dire ; la conversation commence, ou change de sujet. */
  function entendre(q) {
    taire(); deployer(); tourner(0);
    if (fil.querySelector(".as-accueil")) { fil.textContent = ""; entete(); }
    [].forEach.call(fil.querySelectorAll(".as-avis, .as-etapes"), function (x) { x.remove(); });
    poser("<p>" + lie(q) + "</p>", "as-moi");
    champ.value = ""; ajuster();
    if (!fin()) champ.blur(); // le clavier du téléphone cachait la réponse
  }
  /** La bonne formule et le prix exact (conseil.js) : quatre questions, moins celles dont on connaît la réponse. */
  function vendre(q, su) {
    if (occupe) return;
    occupe = propose = true; entendre(q);
    conseiller().then(function () {
      var C = window.RagoriaConseil, metier = C.metiers.filter(function (m) { return CHEMIN === "/" + m + "/"; })[0] || "", d;
      function finir(r) {
        if (d) d.remove();
        echanges.push({ q: q, r: C.texte(r, LANGUE, PRIX), c: r }); memoriser();
        offrir(r, C.parle(r, LANGUE), false);
      }
      occupe = false;
      if (su && su.n && !su.choix) { finir({ metier: metier, n: su.n, ou: [], sort: "", mois: su.mois || 12 }); return; }
      d = poser('<p class="as-dit">' + T.quatre + '</p><div class="as-etapes"></div>', "as-bot");
      C.commencer(d.querySelector(".as-etapes"), { langue: LANGUE, metier: metier, n: su && su.n, mois: su && su.mois, fini: finir, change: function () { geste("ecoute", "repos", 900); voirTout(d); } });
    }, function () { occupe = false; parIA(q); });
  }
  /** La question suivante peut être plus haute : son bouton ne doit pas passer sous le champ. */
  function voirTout(d) { var reste = d.offsetTop + d.offsetHeight - fil.scrollTop - fil.clientHeight; if (reste > -6) fil.scrollTop += reste + 6; }
  /** La feuille de prix, et Dossi qui la tend. */
  function offrir(r, dit, relue) {
    var C = window.RagoriaConseil, D = window.RagoriaDossi, d = poser('<p class="as-dit">' + gras(dit) + '</p><div class="as-offre"></div>', "as-bot" + (relue ? " relue" : "")), h = d.querySelector(".as-offre");
    C.feuille(h, r, { langue: LANGUE, prix: PRIX, chemin: CHEMIN, change: memoriser });
    if (D) { var x = D.poser(h.querySelector(".co-elle"), { langue: LANGUE, nom: NOM, geste: relue ? "montre" : "repos" }); if (!relue) setTimeout(function () { x.geste("montre"); }, 350); }
    if (!relue) { geste("accueille", "repos", 2200); if (elle) elle.dit(1200); }
  }
  function demander(q) {
    q = String(q || "").replace(/\s+/g, " ").trim().slice(0, 400);
    if (!q || occupe) { champ.focus(); return; }
    if (VEND.test(q) && !ACHAT.test(q)) {
      var suite = function () { repondre(q); };
      occupe = true;
      conseiller().then(function () { var su = window.RagoriaConseil.comprendre(q); occupe = false; if (su) vendre(q, su); else suite(); }, function () { occupe = false; suite(); });
    } else repondre(q);
  }
  function repondre(q) {
    entendre(q);
    if (SALUT.test(q)) { montrer({ texte: T.bonjour }); return; }
    if (MERCI.test(q)) { montrer({ texte: T.ravi }); geste("ravie", "repos", 1600); return; }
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
      // Une réponse peu sûre non plus : l'IA lit toutes les pages, et ces réponses-là restent proposées si elle ne trouve pas.
      if (!R.sure(l) || q.split(" ").length > 16) { parIA(q, l.slice(0, 2).map(function (x) { return x.f.q; })); return; }
      occupe = true;
      var f = l[0].f;
      donner({ q: q, texte: f.r, sources: [f.s.slice()], aussi: R.voisines(l).map(function (x) { return x.f.q; }) }, attendre()).then(function () { occupe = false; });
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
      '<label class="as-c" data-organisation hidden><span>' + F.organisation + '</span><input name="organisation" type="text" autocomplete="organization" maxlength="160"></label>' +
      '<label class="as-c"><span>' + F.contact + '</span><small id="as-ac">' + F.contactAide + '</small><input name="contact" type="text" autocomplete="email" autocapitalize="none" spellcheck="false" maxlength="200" aria-describedby="as-ac"></label>' +
      '<label class="as-c"><span>' + F.nom + '</span><input name="nom" type="text" autocomplete="name" maxlength="120"></label>' +
      (echanges.length ? '<label class="as-coche"><input type="checkbox" name="joindre" checked><span>' + F.joindre + "</span></label>" : "") +
      '<input class="as-piege" type="text" name="site" tabindex="-1" autocomplete="off" aria-hidden="true">' +
      '<p class="as-erreur" role="alert" hidden></p><button class="btn btn-ink">' + F.envoyer + '</button><small class="as-droits">' + F.garde + '<a href="' + T.confidentialite + '#droits">' + F.droits + "</a>.</small></form>";
    var f = eq.querySelector("form"), E = f.querySelector(".as-erreur"), depuis = Date.now();
    function sujet() { var r = f.querySelector("[name=sujet]:checked"); return r ? r.value : ""; }
    function guider() { var s = sujet(); f.querySelector("#as-am").textContent = T.sujets[s || "autre"][1]; f.querySelector("[data-commande]").hidden = s !== "licence" && s !== "remboursement"; f.querySelector("[data-organisation]").hidden = s !== "devis"; }
    guider();
    if (o.message) { f.message.value = o.message; f.message.style.height = Math.min(f.message.scrollHeight + 2, 230) + "px"; }
    else if (der && !o.vide && (der.rien || !o.sujet)) f.message.value = der.q; // ce qui vient d'être écrit n'est pas à redire
    f.querySelector("fieldset").addEventListener("change", guider);
    eq.scrollTop = 0;
    if (fin()) (!f.message.value ? f.message : sujet() === "devis" ? f.organisation : f.contact).focus({ preventScroll: true });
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
      var pour = sujet() === "devis" && f.organisation.value.trim();
      var corps = { action: "demande", message: f.message.value + (pour ? "\n" + F.devisPour + pour : ""), nom: f.nom.value, sujet: sujet() || "autre", commande: f.querySelector("[data-commande]").hidden ? undefined : f.commande.value, page: CHEMIN, site: f.site.value, depuis_ms: Date.now() - depuis + (echanges.length ? 1500 : 0),
        avant: f.joindre && f.joindre.checked ? echanges.slice(-6).map(function (x) { return { q: x.q, r: x.r.replace(/\*\*/g, "") }; }) : [] };
      corps[contact.indexOf("@") > 0 ? "courriel" : "telephone"] = contact;
      appeler(corps).then(function (r) {
        if (!r.numero) { b.disabled = false; b.textContent = F.envoyer; erreur(r.message || T.panne, r.champ); return; }
        garder(localStorage, "ragoria-demandes", demandes().slice(-4).concat({ numero: r.numero, jeton: r.jeton, limite: r.limite }));
        recu(r); geste("ravie", "repos", 2200);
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
    fil.innerHTML = '<div class="as-accueil"><p>' + T.accueil + '</p></div><div class="as-idees">' + (VENTE ? rang(T.conseil, 'data-conseil class="as-vend"', T.conseilSous) : "") + IDEES.map(function (q) { return rang(q); }).join("") + (VENTE ? "" : rang(T.conseil, "data-conseil", T.conseilSous)) + "</div>";
    if (lien.classList.contains("nouveau")) signaler(true);
  }
  /** À l'arrivée et tant que rien n'est demandé, Dossi est là en grand ; ensuite, son visage suffit. */
  function entete() {
    var grand = enBref() || (!cote && Boolean(fil.querySelector(".as-accueil")));
    boite.classList.toggle("grand", grand);
    boite.querySelector(".as-qui h2").innerHTML = grand ? T.salut + " <span>" + T.je + '<span class="as-souligne">' + NOM + TRAIT + "</span>.</span>" : NOM;
    boite.querySelector(".as-qui p").textContent = cote ? T.sousEquipe : T.sous;
    if (elle) elle.cadrer(grand ? "buste" : "visage");
    if (teinte && inertes.length) teinte.content = grand ? "#fff3d1" : "#111113";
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
    boite.className = "as"; boite.setAttribute("aria-label", NOM + ", " + T.sous);
    boite.innerHTML = '<div class="as-tete"><span class="as-portrait">' + lien.querySelector("img").outerHTML + '</span><div class="as-qui"><h2></h2><p></p></div><button type="button" class="as-neuf" aria-label="' + T.recommencer + '" title="' + T.recommencer + '" hidden><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M19.5 12a7.5 7.5 0 1 1-2.3-5.4M17.6 3v4h-4"/></svg></button><button type="button" class="as-x" aria-label="' + T.fermer + '"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18"/></svg></button></div>' +
      '<div class="as-onglets" role="tablist">' + T.onglets.map(function (t, i) { return '<button type="button" role="tab" id="as-o' + i + '" aria-controls="as-p' + i + '">' + t + "</button>"; }).join("") + "</div>" +
      '<div class="as-fil" id="as-p0" role="tabpanel" aria-labelledby="as-o0" aria-live="polite" tabindex="-1"></div><div class="as-equipe" id="as-p1" role="tabpanel" aria-labelledby="as-o1" tabindex="-1" hidden></div>' +
      '<form class="as-pied"><div class="as-champ"><textarea rows="1" maxlength="400" enterkeyhint="send" aria-label="' + T.champ + '" placeholder="' + T.champ + '"></textarea><button class="as-go" aria-label="' + T.envoyer + '">' + ico("i-up") + '</button></div><button type="button" class="as-vers" data-equipe>' + ico("i-people") + "<span>" + T.onglets[1] + "<small>" + T.court + "</small></span>" + ico("i-arrow") + "</button><p>" + T.note[0] + " <span>" + T.note[1] + '</span> <a href="' + T.confidentialite + '#assistant">' + T.plus + "</a></p></form>";
    // Sans sa mise en page, la fenêtre ne s'ouvre pas. Son script, lui, ne la retarde pas plus d'une seconde : son image fixe suffit.
    var vivante = script(lien.getAttribute("data-dossi")).then(vivre, function () { /* elle garde son image */ });
    var pret = style(lien.getAttribute("data-style")).then(function () { return Promise.race([vivante, new Promise(function (ok) { setTimeout(ok, 1000); })]); });
    document.body.appendChild(boite);
    fil = boite.querySelector(".as-fil"); eq = boite.querySelector(".as-equipe"); form = boite.querySelector(".as-pied"); champ = form.querySelector("textarea");
    form.addEventListener("submit", function (e) { e.preventDefault(); demander(champ.value); });
    champ.addEventListener("input", function () { ajuster(); geste("ecoute", "repos", 2400); });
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
      else if (b.hasAttribute("data-conseil")) vendre(T.conseil);
      else if (b.hasAttribute("data-equipe") || b.id === "as-o1") equipe({ sujet: b.getAttribute("data-sujet"), message: b.getAttribute("data-message"), neuve: Boolean(b.closest(".as-suites")) });
      else if (b.hasAttribute("data-neuve")) formulaire({});
      else if (b.id === "as-o0") { tourner(0); if (fin()) champ.focus(); }
      else if (b.classList.contains("as-page") && b.pathname === location.pathname && montrerIci(b)) e.preventDefault();
    });
    window.addEventListener("resize", cadrer);
    if (window.visualViewport) { visualViewport.addEventListener("resize", place); visualViewport.addEventListener("scroll", place); }
    echanges = lire(sessionStorage, "ragoria-aide") || [];
    tourner(0);
    if (echanges.length) relire(); else accueil();
    entete();
    boite.querySelector(".as-neuf").hidden = !echanges.length;
    return pret;
  }
  /** La conversation de la page précédente, telle quelle ; une feuille de prix se redessine quand son script est là. */
  function relire() {
    var prix = echanges.some(function (x) { return x.c; });
    function ecrire() { fil.textContent = ""; echanges.forEach(function (x) { poser("<p>" + lie(x.q) + "</p>", "as-moi"); if (x.c && window.RagoriaConseil) offrir(x.c, window.RagoriaConseil.parle(x.c, LANGUE), true); else montrer({ texte: x.r, sources: x.s, ia: x.ia }, true); }); }
    ecrire();
    if (prix) conseiller().then(ecrire, function () { /* le texte suffit */ });
  }
  /** Dossi prend vie dans l'en-tête. Sur ordinateur, son regard suit la souris ; elle se tait quand on quitte la page. */
  function vivre() {
    var D = window.RagoriaDossi, hote = boite.querySelector(".as-portrait"), repos = 0, avant = 0;
    elle = D.poser(hote, { langue: LANGUE, nom: NOM, vue: boite.classList.contains("grand") || boite.classList.contains("bref") ? "buste" : "visage" });
    D.voix(LANGUE); // certains navigateurs ne donnent leurs voix qu'à la deuxième demande
    window.addEventListener("pagehide", taire);
    if (fin()) document.addEventListener("pointermove", function (e) {
      if (!boite.open || e.timeStamp - avant < 90) return;
      avant = e.timeStamp; elle.regarder(e.clientX, e.clientY);
      clearTimeout(repos); repos = setTimeout(function () { if (elle.nom() === "repos") elle.geste("repos"); }, 1600);
    }, { passive: true });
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
      if (teinte) teinte.content = boite.classList.contains("grand") ? "#fff3d1" : "#111113";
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
      ferme = false; taire();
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
        setTimeout(function () { geste("accueille", "repos", 3200); }, 500);
        // La première réponse doit venir tout de suite : on la prépare, sauf si la connexion est comptée ou très lente.
        var c = navigator.connection || {};
        if (!c.saveData && !/2g/.test(c.effectiveType || "")) setTimeout(function () { preparer().catch(function () { /* on réessaiera à la question */ }); }, 2500);
        return;
      }
      deployer(o.reprise);
      if (o.conseil) vendre(T.conseil);
      else if (o.question) demander(o.question);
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
      ouvrir({ conseil: a.getAttribute("data-assistant") === "conseil", personne: a.getAttribute("data-assistant") === "personne" || (a === lien && a.classList.contains("nouveau")), question: a.getAttribute("data-question"), sujet: a.getAttribute("data-sujet"), message: a.getAttribute("data-message") });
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

  /* ——— L'arrivée : une fois par visite, et jamais devant une page déjà commencée, un achat, l'assistance ou une demande qu'on suit ——— */
  function accueillir() {
    nouvelles();
    if (large() && lire(sessionStorage, "ragoria-fenetre")) { ouvrir({ reprise: true }); return; }
    if (lire(sessionStorage, "ragoria-vu") || lire(sessionStorage, "ragoria-aide") || /^\/(?:acheter|assistance)\//.test(CHEMIN) || /[?&](?:demander|commande)=|#suivi\//.test(location.href) || window.pageYOffset > 200 || window.innerHeight < 520) return;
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
