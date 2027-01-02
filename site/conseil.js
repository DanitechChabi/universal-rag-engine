// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
/* Le conseil de Dossi (ADR-0139) : quatre questions, puis la formule et le prix exact. Aucune IA ici : le prix se calcule comme sur la
   page Tarifs, et chaque conseil reprend ce que le site dit déjà. Les réponses restent dans la page ; elles ne partent que si le
   visiteur demande le devis, dans un message qu'il relit. */
(function (global) {
  "use strict";
  var TEXTES = {
    fr: {
      nom: "Trouver ma formule", pas: "Question {i} sur 4", retour: "Revenir", suite: "Continuer", moins: "Moins", plus: "Plus",
      q: ["Quel est votre métier ?", "Combien de personnes vont chercher dans les documents ?", "Où sont vos documents aujourd’hui ?", "Des extraits de vos documents peuvent-ils sortir de chez vous ?"],
      aide: ["", "Comptez aussi celles qui cherchent une fois par semaine.", "Une ou plusieurs réponses.", "L’IA en ligne en lit quelques lignes pour répondre. Vos fichiers, eux, ne bougent pas."],
      metiers: { archivistes: ["Archives"], administrations: ["Administration"], "notaires-avocats": ["Notaire, avocat"], "banques-microfinance": ["Banque, finance"],
        "ressources-humaines": ["Ressources humaines"], "ong-projets": ["ONG, projet"], "ecoles-universites": ["École, université"], "cliniques-sante": ["Santé"], autre: ["Autre métier"] },
      ou: { ordi: ["Sur des ordinateurs", "sur des ordinateurs"], partage: ["Dans un dossier partagé", "dans un dossier partagé"], nuage: ["Google Drive, OneDrive, SharePoint", "dans Google Drive, OneDrive ou SharePoint"], ged: ["Dans une GED", "dans une GED"], papier: ["Encore sur papier", "encore sur papier"] },
      sort: { oui: ["Oui, quelques lignes", "Quelques extraits peuvent sortir de chez nous."], non: ["Non, rien ne doit sortir", "Rien ne doit sortir de chez nous."], "?": ["Je ne sais pas encore", ""] },
      une: "une personne", des: "{n} personnes", pour: "Pour {p}", mois: ["mois", "mois"], parMois: "par mois", soit: "soit **{t}** pour {m}. L’installation sur votre serveur et la formation sont en plus, sur devis.", unMois: "Un mois à la fois, renouvelé quand vous voulez. L’installation sur votre serveur et la formation sont en plus, sur devis.",
      seul: "Vous cherchez pour vous : commencez sans payer, sur votre ordinateur.", equipe: "Pour {p}, je vous conseille Ragoria sur votre serveur. Chacun a son compte et ne voit que ce qu’il a le droit d’ouvrir.",
      zero: "pour commencer", ensuite: "7 jours d’essai, sans carte. Ensuite, **{x} par mois** si vous cherchez tous les jours ; sinon, le forfait gratuit reste, avec moins de questions.",
      points: { sansServeur: "Pas de serveur ? La même licence s’active sur l’ordinateur de chacun, avec ses propres documents.", papier: "Numérisez d’abord vos papiers. Ragoria lit les scans, et moins bien l’écriture à la main.",
        nuageSeul: "Google Drive, OneDrive et SharePoint se branchent avec la formule à {x}, pas avec le forfait gratuit.", nuage: "Google Drive, OneDrive et SharePoint se branchent directement.", ged: "Alfresco et Nextcloud se branchent déjà. M-Files est annoncé pour bientôt.",
        non: "**Rien ne sort** : l’IA s’installe chez vous. Prévoyez 16 Go de mémoire.", oui: "L’IA en ligne vous convient : elle répond vite, même sur un petit ordinateur.", "?": "Rien à décider maintenant : l’IA en ligne se coupe dans les réglages.", essai: "Essayez d’abord sur un seul ordinateur : 7 jours, sans carte." },
      devis: "Recevoir ce devis", unDevis: "Recevoir un devis", essayer: "Essayer gratuitement", essayerAvant: "Essayer d’abord", voir: "Un exemple pour votre métier", duree: "Durée",
      lettre: ["Bonjour, nous voulons Ragoria pour {p}, pendant {m}, soit {t}. Combien coûterait l’installation sur notre serveur ?", "Métier : {c}.", "Nos documents : {l}.", "Combien coûterait la numérisation de nos papiers ?"],
      lettreSeul: ["Bonjour, je voudrais Ragoria pour une personne, pendant {m}, soit {t}.", "Métier : {c}.", "Mes documents : {l}.", "Combien coûterait la numérisation de mes papiers ?"],
      bref: "Pour {p} : {x} par mois, soit {t} pour {m}. L’installation sur un serveur et la formation se font sur devis.", brefSeul: "Pour une personne : 7 jours d’essai sans carte, puis {x} par mois, ou le forfait gratuit.",
    },
    en: {
      nom: "Find my plan", pas: "Question {i} of 4", retour: "Back", suite: "Continue", moins: "Less", plus: "More",
      q: ["What is your line of work?", "How many people will search the documents?", "Where are your documents today?", "May extracts of your documents leave your premises?"],
      aide: ["", "Count those who search once a week too.", "One or several answers.", "The online AI reads a few lines of them to answer. Your files themselves do not move."],
      metiers: { archivistes: ["Archives"], administrations: ["Public body"], "notaires-avocats": ["Notary, lawyer"], "banques-microfinance": ["Bank, finance"],
        "ressources-humaines": ["Human resources"], "ong-projets": ["NGO, project"], "ecoles-universites": ["School, university"], "cliniques-sante": ["Health"], autre: ["Something else"] },
      ou: { ordi: ["On computers", "on computers"], partage: ["In a shared folder", "in a shared folder"], nuage: ["Google Drive, OneDrive, SharePoint", "in Google Drive, OneDrive or SharePoint"], ged: ["In a document system", "in a document management system"], papier: ["Still on paper", "still on paper"] },
      sort: { oui: ["Yes, a few lines", "A few extracts may leave our premises."], non: ["No, nothing may leave", "Nothing may leave our premises."], "?": ["I do not know yet", ""] },
      une: "one person", des: "{n} people", pour: "For {p}", mois: ["month", "months"], parMois: "per month", soit: "that is **{t}** for {m}. Installation on your server and training are extra, by quote.", unMois: "One month at a time, renewed when you wish. Installation on your server and training are extra, by quote.",
      seul: "You search for yourself: start without paying, on your own computer.", equipe: "For {p}, I suggest Ragoria on your server. Each person has an account and sees only what they are allowed to open.",
      zero: "to start", ensuite: "7-day trial, no card. After that, **{x} per month** if you search every day; otherwise the free plan stays, with fewer questions.",
      points: { sansServeur: "No server? The same licence can be activated on each person’s computer, with their own documents.", papier: "Scan your papers first. Ragoria reads scans, and handwriting less well.",
        nuageSeul: "Google Drive, OneDrive and SharePoint come with the {x} plan, not with the free one.", nuage: "Google Drive, OneDrive and SharePoint connect directly.", ged: "Alfresco and Nextcloud already connect. M-Files is announced for soon.",
        non: "**Nothing leaves**: the AI is installed on your premises. Plan for 16 GB of memory.", oui: "The online AI suits you: it answers quickly, even on a small computer.", "?": "Nothing to decide now: the online AI can be turned off in the settings.", essai: "Try it first on a single computer: 7 days, no card." },
      devis: "Get this quote", unDevis: "Get a quote", essayer: "Try it for free", essayerAvant: "Try it first", voir: "An example for your line of work", duree: "Period",
      lettre: ["Hello, we would like Ragoria for {p}, for {m}, that is {t}. What would it cost to install it on our server?", "Line of work: {c}.", "Our documents: {l}.", "What would it cost to have our papers scanned?"],
      lettreSeul: ["Hello, I would like Ragoria for one person, for {m}, that is {t}.", "Line of work: {c}.", "My documents: {l}.", "What would it cost to have my papers scanned?"],
      bref: "For {p}: {x} per month, that is {t} for {m}. Installation on a server and training are by quote.", brefSeul: "For one person: a 7-day trial with no card, then {x} per month, or the free plan.",
    },
  };
  var PAGES = ["archivistes", "administrations", "notaires-avocats", "banques-microfinance", "ressources-humaines", "ong-projets", "ecoles-universites", "cliniques-sante"], MOIS = [1, 3, 6, 12], MAX = 1000;

  function txt(s) { return String(s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }
  function gras(s) { return txt(s).replace(/ ([?!:;»])/g, "\u00a0$1").replace(/(\d) (?=\d{3}|Go|FCFA|GB)/g, "$1\u00a0").replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>"); }
  function argent(x, langue) { return langue === "en" ? "FCFA " + x.toLocaleString("en-GB") : x.toLocaleString("fr-FR").replace(/\s/g, "\u00a0") + "\u00a0FCFA"; }
  function dire(modele, v) { return modele.replace(/\{(\w+)\}/g, function (t, k) { return v[k] === undefined ? "" : v[k]; }); }
  function gens(T, n) { return n > 1 ? dire(T.des, { n: n }) : T.une; }
  function duree(T, m) { return m + " " + T.mois[m > 1 ? 1 : 0]; }

  /* ——— « Nous sommes 12, combien pour un an ? » ——— */
  var UNITES = { un: 1, une: 1, deux: 2, trois: 3, quatre: 4, cinq: 5, six: 6, sept: 7, huit: 8, neuf: 9, dix: 10, onze: 11, douze: 12, treize: 13, quatorze: 14, quinze: 15, seize: 16, vingt: 20, vingts: 20, trente: 30, quarante: 40, cinquante: 50, soixante: 60, cent: 100, cents: 100,
    one: 1, two: 2, three: 3, four: 4, five: 5, seven: 7, eight: 8, nine: 9, ten: 10, eleven: 11, twelve: 12, thirteen: 13, fourteen: 14, fifteen: 15, sixteen: 16, seventeen: 17, eighteen: 18, nineteen: 19, twenty: 20, thirty: 30, forty: 40, fifty: 50, sixty: 60, seventy: 70, eighty: 80, ninety: 90, hundred: 100 };
  var ENVIRON = { dizaine: 10, douzaine: 12, quinzaine: 15, vingtaine: 20, trentaine: 30, quarantaine: 40, cinquantaine: 50, centaine: 100, dozen: 12 };
  var MOT = "(?:" + Object.keys(UNITES).join("|") + ")", SUITE = new RegExp("\\b" + MOT + "(?:(?:[ -]|[ -]et[ -]| and )" + MOT + ")*\\b", "g");
  /** Tout en minuscules, sans accents, et les nombres écrits en lettres deviennent des chiffres. */
  function plat(s) {
    return s.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/[’']/g, " ").replace(/[\s\u00a0\u202f]+/g, " ")
      .replace(/\b(?:une?|an?) (dizaine|douzaine|quinzaine|vingtaine|trentaine|quarantaine|cinquantaine|centaine|dozen)\b/g, function (t, m) { return ENVIRON[m]; })
      .replace(SUITE, function (t) { return t.split(/[ -](?:et[ -]|and )?/).reduce(function (x, m) { var v = UNITES[m]; return v === 100 ? Math.max(1, x) * 100 : v === 20 && x % 100 === 4 ? x - 4 + 80 : x + v; }, 0); })
      .replace(/(\d) (?=\d{3}\b)/g, "$1");
  }
  var GENS = /\b(\d{1,6}) (?:\S+ )?(?:personnes?|utilisat\w+|agents?|collegues?|employes?|salaries?|collaborat\w+|postes?|comptes?|membres?|archivistes?|avocats?|notaires?|clercs?|juristes?|comptables?|enseignants?|professeurs?|medecins?|infirmi\w+|secretaires?|gestionnaires?|licences|licenses|people|persons?|users?|staff|employees|colleagues|seats?|accounts?|lawyers?|teachers?|of us)\b/g;
  var NOUS = /\b(?:nous sommes|nous serons|on est|on sera|on serait|equipe de|service de|cabinet de|etude de|there are|we are|team of|office of|pour|for) (?:environ |a peu pres |about |around )?(\d{1,6})\b(?! ?(?:%|go|mo|gb|mb|pages?|documents?|dossiers?|fichiers?|fcfa|francs?|f\b|euros?|dollars?|\$|files?|folders?|equipes?|[.,]\d))/g;
  var TEMPS = /\b(\d{1,3}) ?(mois|ans?|annees?|months?|years?|jours?|days?|semaines?|weeks?|heures?|hours?|minutes?)\b/g;
  var PRIX = /\b(?:prix|cout\w*|combien|tarifs?|pay\w+|devis|budget|abonnement|montant|factur\w*|price\w*|cost\w*|how much|pay|quote|fee|licences?|licenses?|formules?|forfaits?|plans?)\b/;
  var CHOIX = /\b(?:quel(?:le)?s?|la bonne|le bon|la meilleure|le meilleur|choisir|which|what|best|right|choose) (?:1 |ma |la |le |a |my |the )?(?:formules?|forfaits?|licences?|licenses?|offres?|abonnements?|plans?)\b|\b(?:conseille[rz]?|recommande[rz]?)[ -](?:moi|nous)\b|\b(?:que|quoi|lequel|laquelle) (?:me |nous )?(?:conseill|recommand)\w+|\b(?:trouver|find) (?:ma|my) (?:formule|plan)\b|\b(?:advise|recommend)\b/;
  /** Le plus grand nombre trouvé : dans « une licence pour 3 avocats », c'est 3. */
  function plusGrand(motif, q, moins) { var m, n = 0; motif.lastIndex = 0; while ((m = motif.exec(q))) n = Math.max(n, Number(m[1])); return n >= moins ? n : 0; }
  /** Une question de prix ou de choix ? Rend { n, mois, choix }, ou rien si l'assistante doit répondre autrement. */
  function comprendre(question) {
    var q = plat(question), n, mois = 0, t;
    TEMPS.lastIndex = 0;
    while ((t = TEMPS.exec(q))) if (/^(?:mois|month)/.test(t[2])) mois = Number(t[1]); else if (/^(?:an|year)/.test(t[2])) mois = Number(t[1]) * 12;
    if (!mois && /\b(?:par an|a l annee|annuel\w*|per year|a year|yearly)\b/.test(q)) mois = 12;
    mois = mois ? MOIS.filter(function (m) { return m >= mois; })[0] || 12 : 0;
    q = q.replace(TEMPS, " ");
    n = plusGrand(GENS, q, 1) || plusGrand(NOUS, q, 2);
    if (n > MAX) n = 0;
    if (CHOIX.test(q)) return { n: n, mois: mois, choix: true };
    return n && PRIX.test(q) ? { n: n, mois: mois } : null;
  }

  /* ——— Les quatre questions ——— */
  /** o : { langue, metier, n, mois, fini(r) }. Ce qu'on sait déjà (le métier de la page, le nombre écrit) n'est pas redemandé. */
  function commencer(hote, o) {
    var T = TEXTES[o.langue], r = { metier: o.metier || "", n: o.n || 0, ou: [], sort: "", mois: o.mois || 12 }, etapes = [0, 1, 2, 3].filter(function (i) { return !(i === 0 && r.metier) && !(i === 1 && r.n); }), rang = 0, n = r.n || 2;
    hote.className += " co";
    function suivant(s) { var p = s > 0 ? (n < 10 ? 1 : n < 50 ? 5 : n < 200 ? 25 : 100) : n <= 10 ? 1 : n <= 50 ? 5 : n <= 200 ? 25 : 100; return Math.max(1, Math.min(MAX, n + s * p)); }
    function choix(liste, pris, multiple, classe) { return '<div class="co-choix' + (classe || "") + '">' + Object.keys(liste).map(function (k) { return '<button type="button" data-v="' + k + '" aria-pressed="' + pris(k) + '"' + (multiple ? ' class="co-plusieurs"' : "") + ">" + txt(liste[k][0]) + "</button>"; }).join("") + "</div>"; }
    function dessiner(sens) {
      var i = etapes[rang], corps = i === 0 ? choix(T.metiers, function (k) { return r.metier === k; }, false, " co-deux")
        : i === 1 ? '<div class="co-nombre"><button type="button" data-pas="-1" aria-label="' + T.moins + '">−</button><input type="number" inputmode="numeric" min="1" max="' + MAX + '" value="' + n + '" aria-label="' + T.q[1] + '"><button type="button" data-pas="1" aria-label="' + T.plus + '">+</button></div><div class="co-choix co-vite">' + [1, 5, 10, 25, 50].map(function (x) { return '<button type="button" data-n="' + x + '" aria-pressed="' + (x === n) + '">' + x + "</button>"; }).join("") + "</div>"
          : i === 2 ? choix(T.ou, function (k) { return r.ou.indexOf(k) >= 0; }, true) : choix(T.sort, function (k) { return r.sort === k; });
      hote.innerHTML = '<div class="co-haut"><span class="co-pas" role="img" aria-label="' + dire(T.pas, { i: rang + 1 }).replace("4", etapes.length) + '">' + etapes.map(function (e, k) { return "<i" + (k <= rang ? ' class="fait"' : "") + "></i>"; }).join("") + "</span>" + (rang ? '<button type="button" class="co-retour">' + T.retour + "</button>" : "") + "</div>" +
        '<fieldset><legend tabindex="-1">' + gras(T.q[i]) + "</legend>" + (T.aide[i] ? "<p>" + gras(T.aide[i]) + "</p>" : "") + corps + "</fieldset>" + (i === 1 || i === 2 ? '<button type="button" class="btn btn-ink co-suite"' + (i === 2 && !r.ou.length ? " disabled" : "") + ">" + T.suite + "</button>" : "");
      if (sens && hote.animate && !matchMedia("(prefers-reduced-motion: reduce)").matches) hote.querySelector("fieldset").animate([{ opacity: 0, transform: "translateX(" + sens * 18 + "px)" }, { opacity: 1, transform: "none" }], { duration: 220, easing: "cubic-bezier(.2, .7, .2, 1)" });
      if (sens) hote.querySelector("legend").focus({ preventScroll: true });
      if (o.change) o.change();
    }
    function avancer() {
      if (etapes[rang] === 1) r.n = n;
      if (++rang < etapes.length) { dessiner(1); return; }
      o.fini(r);
    }
    hote.addEventListener("click", function (e) {
      var b = e.target.closest("button"), i = etapes[rang], v;
      if (!b) return;
      v = b.getAttribute("data-v");
      if (b.classList.contains("co-retour")) { rang--; dessiner(-1); } else if (b.classList.contains("co-suite")) avancer();
      else if (b.hasAttribute("data-pas") || b.hasAttribute("data-n")) {
        n = b.hasAttribute("data-n") ? Number(b.getAttribute("data-n")) : suivant(Number(b.getAttribute("data-pas")));
        hote.querySelector("input").value = n; marquer();
      } else if (i === 2 && v) {
        var k = r.ou.indexOf(v);
        if (k < 0) r.ou.push(v); else r.ou.splice(k, 1);
        b.setAttribute("aria-pressed", String(k < 0)); hote.querySelector(".co-suite").disabled = !r.ou.length;
      } else if (v) { if (i === 0) r.metier = v; else r.sort = v; b.setAttribute("aria-pressed", "true"); avancer(); }
    });
    function marquer() { [].forEach.call(hote.querySelectorAll("[data-n]"), function (x) { x.setAttribute("aria-pressed", String(Number(x.getAttribute("data-n")) === n)); }); }
    hote.addEventListener("input", function (e) { var x = Math.round(Number(e.target.value)); if (x >= 1 && x <= MAX) { n = x; marquer(); } });
    hote.addEventListener("change", function (e) { if (e.target.type === "number") e.target.value = n; });
    hote.addEventListener("keydown", function (e) { if (e.key === "Enter" && e.target.type === "number") { e.preventDefault(); avancer(); } });
    if (!etapes.length) { o.fini(r); return; }
    dessiner(0);
  }

  /* ——— Ce qu'elle conseille ——— */
  function points(r, T, x) {
    var P = T.points, l = [], seul = r.n === 1;
    if (r.ou.indexOf("papier") >= 0) l.push(P.papier);
    if (r.ou.indexOf("nuage") >= 0) l.push(seul ? dire(P.nuageSeul, { x: x }) : P.nuage);
    if (r.ou.indexOf("ged") >= 0) l.push(P.ged);
    if (r.sort) l.push(P[r.sort]);
    if (!seul && r.n <= 5 && l.length < 3) l.push(P.sansServeur);
    if (!seul && l.length < 3) l.push(P.essai);
    return l;
  }
  /** Le message du devis, une ligne par information, à relire ; le nom de l'organisation a son champ. */
  function message(r, langue, prix) {
    var T = TEXTES[langue], L = r.n > 1 ? T.lettre : T.lettreSeul, v = { p: gens(T, r.n), m: duree(T, r.mois), t: argent(prix * r.n * r.mois, langue), c: r.metier && r.metier !== "autre" ? T.metiers[r.metier][0] : "", l: r.ou.map(function (k) { return T.ou[k][1]; }).join(", ") };
    return [dire(L[0], v), v.c && dire(L[1], v), v.l && dire(L[2], v), r.sort && T.sort[r.sort][1], r.ou.indexOf("papier") >= 0 && L[3]].filter(Boolean).join("\n").replace(/[\u00a0\u202f]/g, " ");
  }
  function texte(r, langue, prix) { var T = TEXTES[langue]; return dire(r.n > 1 ? T.bref : T.brefSeul, { p: gens(T, r.n), x: argent(prix * r.n, langue), m: duree(T, r.mois), t: argent(prix * r.n * r.mois, langue) }); }
  function parle(r, langue) { var T = TEXTES[langue]; return r.n > 1 ? dire(T.equipe, { p: gens(T, r.n) }) : T.seul; }
  /** La feuille de prix. Changer la durée refait le calcul sous les yeux. */
  function feuille(hote, r, o) {
    var T = TEXTES[o.langue], seul = r.n === 1, base = o.langue === "en" ? "/en" : "", x = argent(o.prix * r.n, o.langue), voir = PAGES.indexOf(r.metier) >= 0 && o.chemin !== "/" + r.metier + "/", liste = points(r, T, x);
    hote.className += " co-feuille";
    hote.innerHTML = '<div class="co-titre"><div><p class="co-pour">' + gras(dire(T.pour, { p: gens(T, r.n) })) + (r.metier && r.metier !== "autre" ? "<small>" + txt(T.metiers[r.metier][0]) + "</small>" : "") + '</p><p class="co-prix"><strong>' + (seul ? argent(0, o.langue) : x) + "</strong> <span>" + (seul ? T.zero : T.parMois) + "</span></p></div>" + '<span class="co-elle" aria-hidden="true"></span></div>' +
      (seul ? '<p class="co-soit">' + gras(dire(T.ensuite, { x: x })) + "</p>" : '<div class="co-mois" role="group" aria-label="' + T.duree + '">' + MOIS.map(function (m) { return '<button type="button" data-mois="' + m + '">' + duree(T, m) + "</button>"; }).join("") + '</div><p class="co-soit" aria-live="polite"></p>') +
      '<div class="co-btns">' + (seul ? '<a class="btn btn-gold" href="' + base + '/installer/">' + T.essayer + '</a><button type="button" class="btn btn-line" data-equipe data-sujet="devis">' + T.unDevis + "</button>" : '<button type="button" class="btn btn-gold" data-equipe data-sujet="devis">' + T.devis + '</button><a class="btn btn-line" href="' + base + '/installer/">' + T.essayerAvant + "</a>") + "</div>" +
      (liste.length ? "<ul>" + liste.map(function (p) { return '<li><svg class="i" aria-hidden="true"><use href="#i-check"/></svg><span>' + gras(p) + "</span></li>"; }).join("") + "</ul>" : "") +
      (voir ? '<a class="co-voir" href="' + base + "/" + r.metier + '/">' + T.voir + "</a>" : "");
    function poser() {
      hote.querySelector("[data-equipe]").setAttribute("data-message", message(r, o.langue, o.prix));
      if (seul) return;
      hote.querySelector(".co-soit").innerHTML = r.mois === 1 ? gras(T.unMois) : gras(dire(T.soit, { t: argent(o.prix * r.n * r.mois, o.langue), m: duree(T, r.mois) }));
      [].forEach.call(hote.querySelectorAll("[data-mois]"), function (b) { b.setAttribute("aria-pressed", String(Number(b.getAttribute("data-mois")) === r.mois)); });
    }
    hote.addEventListener("click", function (e) { var b = e.target.closest("[data-mois]"); if (b) { r.mois = Number(b.getAttribute("data-mois")); poser(); if (o.change) o.change(r); } });
    poser();
  }

  global.RagoriaConseil = { comprendre: comprendre, commencer: commencer, feuille: feuille, message: message, texte: texte, parle: parle, points: function (r, langue, prix) { return points(r, TEXTES[langue], argent(prix, langue)); }, textes: TEXTES, metiers: PAGES };
})(window);
