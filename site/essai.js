// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
/* Essai sans inscription (ADR-0123) : trois documents fictifs, une question libre, la réponse et la page qui la prouve.
   Tout se passe dans la page : aucune question n'est envoyée ni gardée. Les réponses sont écrites d'avance dans
   essai-fr.js et essai-en.js ; ce fichier retrouve celle qui convient, ou dit qu'il n'y en a pas. */
(function (global) {
  "use strict";

  /* ——— Comprendre la question ——— */
  var OUTILS = {
    fr: "le la les un une des du de d l au aux et en dans sur par pour avec ce cet cette ces mon ma mes ton ta tes son sa ses notre nos votre vos leur leurs il elle ils elles on je j tu nous vous me m te t se s ne n pas est sont etait a ont ai as y que qu quel quelle quels quelles dont vers entre chez".split(" "),
    en: "the a an of to in on at by for with this that these those my your his her its our their it he she they we you i me us is are was were be been do does did has have had not and from as into about".split(" ")
  };
  // Mots de toute question : leur absence des documents ne dit rien du sujet.
  var NEUTRES = {
    fr: "comment pourquoi quand combien peut peux pouvez puis dois doit faut faire fait fais dire dites donne donner donnez montre montrer savoir avoir etre suis cela apres avant encore plus moins tout tous toute toutes selon document documents fichier fichiers page question reponse chercher trouver trouve voir veux voudrais aimerais plait bonjour exactement juste seulement actuellement existe passe quoi autre meme alors cas chose nombre combien ici aussi bien depuis pendant exact exacte liste info infos information informations indique explique comme paye payer paie coute couter vendre acheter signer signe mettre prendre garder envoyer recevoir recu devenir devient arrive arriver commence commencer finir permettre permis autorise autoriser autorisee obligatoire possible besoin rendre perdre perd gagner changer augmente augmenter baisser utiliser servir sert contenir contient apporter remettre refuser accepter accepte prevoir prevu prevoit parle parler concerne travailler vouloir veut chaque mois jour jours annee annees ans semaine date total actuel nouveau premier premiere dernier derniere trois deux monsieur madame merci gens argent petit grand vraiment normal sinon combine quelqu quelque dedans".split(" "),
    en: "how why when what which who where much many can could may must should would need give show tell find know have make please hello exactly just only currently long after before more less all any some there here document documents file files page question answer according list info information explain happens happen case thing long between among same something anything someone money period day days week month months year years date total current new first last next still now today want wants like use used buy sell pay pays paid payment send receive get got give given take keep put throw away start started begin finish finished needs allowed allow possible required mandatory change changes changed difference differences different example person really normal small big thanks".split(" ")
  };
  var FINS = {
    fr: /(?:issement|ement|ation|ateur|atrice|euse|eur|able|ive|if|ante|ant|aient|erait|eront|iez|ion|ee|er|ez|ait|e)$/,
    en: /(?:ation|ement|ment|ing|ied|ie|er|ed|ly|e|y)$/
  };
  var SALUTS = /^(?:bonjour|bonsoir|salut|coucou|hello|hi|hey|good|morning|evening|afternoon|ca|va|merci|thanks|thank|test|ok)$/;
  var MAISON = /^(?:ragoria|logiciel|application|appli|app|software|licence|license|abonnement|subscription)$/;

  function normer(s) {
    return String(s).toLowerCase().replace(/œ/g, "oe").replace(/æ/g, "ae").normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/m²/g, "m2").replace(/[^a-z0-9]+/g, " ").trim();
  }
  function racine(m, langue) {
    if (m.length < 4 || /\d/.test(m)) return m;
    m = m.replace(/(?:s|x)$/, ""); // le pluriel d'abord : « papiers » et « papier » ont la même racine
    var r = m.replace(FINS[langue], "");
    return r.length >= 3 ? r : m;
  }
  function decouper(q, langue) {
    // « 25 000 » se lit comme un seul nombre.
    return normer(String(q).replace(/(\d)[\s\u00a0\u202f.,](?=\d{3}\b)/g, "$1")).split(" ").filter(function (m) { return m && OUTILS[langue].indexOf(m) < 0; });
  }
  // Une lettre de trop, de moins, changée ou deux lettres inversées : une faute de frappe sur téléphone.
  function presque(a, b) {
    if (a === b) return true;
    if (Math.min(a.length, b.length) < 5 || Math.abs(a.length - b.length) > 1) return false;
    var i = 0;
    while (i < a.length && a[i] === b[i]) i++;
    if (a.length === b.length) return a.slice(i + 1) === b.slice(i + 1) || (a[i] === b[i + 1] && a[i + 1] === b[i] && a.slice(i + 2) === b.slice(i + 2));
    return a.length > b.length ? a.slice(i + 1) === b.slice(i) : a.slice(i) === b.slice(i + 1);
  }

  /** Tout ce dont parlent les documents d'un métier et les questions qu'on peut leur poser (racines). */
  function vocabulaire(metier, langue) {
    if (metier.voc) return metier.voc;
    var v = Object.create(null);
    function ajouter(t) { decouper(t, langue).forEach(function (m) { v[m] = 1; v[racine(m, langue)] = 1; }); }
    Object.keys(metier.docs).forEach(function (k) {
      var d = metier.docs[k]; ajouter(d.t + " " + d.s);
      Object.keys(d.p).forEach(function (n) { d.p[n].forEach(function (b) { ajouter(b.slice(b[0] === "p" ? 2 : 1).join(" ").replace(/,/g, " ")); }); });
    });
    metier.faits.forEach(function (f) { ajouter(f.q + " " + f.c.join(" ").replace(/,/g, " ") + " " + (f.b || []).join(" ")); });
    metier.voc = v;
    return v;
  }

  /** La réponse qui convient à la question : { fait }, { hors }, { bonjour } ou { maison } (question sur Ragoria). */
  function chercher(metier, question, langue) {
    var mots = decouper(question, langue), racines = mots.map(function (m) { return racine(m, langue); });
    if (!mots.length) return { hors: true };
    var voc = vocabulaire(metier, langue);
    var neutres = mots.map(function (m, i) { return NEUTRES[langue].some(function (x) { return x === m || racine(x, langue) === racines[i]; }); });
    var connus = mots.map(function (m, i) { return !!voc[m] || !!voc[racines[i]] || neutres[i]; });
    // La faute de frappe n'est cherchée que pour un mot inconnu : « coûte » ne doit pas devenir « route ».
    function contient(liste) {
      return liste.some(function (syn) {
        var n = normer(syn), r = racine(n, langue);
        return racines.some(function (x, i) { return x === r || mots[i] === n || (!connus[i] && presque(mots[i], n)); });
      });
    }
    // Ce dont la question parle et qui n'est nulle part dans ces documents. Une année ou un numéro inconnu compte double.
    var etrangers = 0;
    mots.forEach(function (m, i) {
      if (connus[i] || (m.length < 4 && !/\d/.test(m)) || Object.keys(voc).some(function (v) { return presque(m, v); })) return;
      etrangers += /\d{3}/.test(m) ? 2 : 1;
    });
    if (mots.every(function (m) { return SALUTS.test(m); })) return { bonjour: true };
    var meilleur = null, partiel = null;
    metier.faits.forEach(function (f) {
      var trouves = f.c.filter(contient).length, note = trouves * 2 + (f.w || 0);
      (f.b || []).forEach(function (b) { if (contient([b])) note += 0.7; });
      decouper(f.q, langue).forEach(function (m) { if (contient([m])) note += 0.3; });
      if (trouves > etrangers && trouves === f.c.length && (!meilleur || note > meilleur.note + 1e-6)) meilleur = { f: f, note: note };
      // Un mot de la question elle-même (« comment ») ne suffit pas à deviner le sujet.
      var sujet = f.s && mots.some(function (m, i) { return !neutres[i] && f.c.some(function (g) { return g.some(function (syn) { return racine(normer(syn), langue) === racines[i]; }); }); });
      if (sujet && (!partiel || note > partiel.note + 1e-6)) partiel = { f: f, note: note };
    });
    if (meilleur) return { fait: meilleur.f };
    if (mots.some(function (m) { return MAISON.test(m); })) return { maison: true };
    // Un ou deux mots seulement (« dispensaire ») : la réponse la plus proche rend service.
    if (partiel && !etrangers && mots.length <= 2) return { fait: partiel.f };
    return { hors: true };
  }

  /* ——— Écrire ——— */
  var MOTS = {
    fr: {
      docs: "Vos documents", question: "Votre question", reponse: "La réponse", preuve: "La page qui le prouve",
      trois: "3 documents", ecrire: "Écrivez votre question…", demander: "Demander", idees: "Ou touchez une de ces questions",
      lecture: "Ragoria lit les trois documents…", page: "page", sur: "sur", source: "Source",
      ici: "C’est écrit ici", libre: "Lecture libre", piege: "absent de ces documents", entiere: "Voir la page entière",
      horsTitre: "La réponse n’est pas dans ces trois documents.",
      horsTexte: "Ragoria le dit et n’invente rien. Avec vos fichiers, il ferait de même.",
      horsPage: "Aucune page à montrer : ces documents ne répondent pas à la question.",
      bonjour: "Bonjour. Posez une question sur ces trois documents, ou touchez une des questions proposées.",
      maison: "Ici, Ragoria ne lit que ces trois documents. Votre question porte sur le logiciel : <a href=\"#faq\">voir la réponse</a>.",
      maisonPage: "Touchez un document pour le lire.",
      envoyer: "Envoyer cet exemple", envoye: "Lien copié", message: "Un exemple de Ragoria à essayer, sans inscription :",
      panne: "La lecture n’a pas pu démarrer. Vérifiez votre connexion, puis choisissez le fichier à nouveau.",
      ancien: "Votre navigateur est trop ancien pour lire un document ici. Essayez avec un autre navigateur."
    },
    en: {
      docs: "Your documents", question: "Your question", reponse: "The answer", preuve: "The page that proves it",
      trois: "3 documents", ecrire: "Type your question…", demander: "Ask", idees: "Or tap one of these questions",
      lecture: "Ragoria is reading the three documents…", page: "page", sur: "of", source: "Source",
      ici: "It is written here", libre: "Just reading", piege: "not in these documents", entiere: "See the whole page",
      horsTitre: "The answer is not in these three documents.",
      horsTexte: "Ragoria says so and makes nothing up. It would do the same with your files.",
      horsPage: "No page to show: these documents do not answer the question.",
      bonjour: "Hello. Ask a question about these three documents, or tap one of the suggestions.",
      maison: "Here, Ragoria only reads these three documents. Your question is about the software: <a href=\"#faq\">see the answer</a>.",
      maisonPage: "Tap a document to read it.",
      envoyer: "Share this example", envoye: "Link copied", message: "A Ragoria example to try, no sign-up:",
      panne: "The reader could not load. Check your connection and choose the file again.",
      ancien: "Your browser is too old to read a document here. Try another browser."
    }
  };
  var N = "\u00a0";
  function esc(s) { return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;"); }
  // Espaces insécables : « 18 450 000 FCFA » et « prix ? » ne se coupent jamais en fin de ligne.
  function typo(s) {
    return s.replace(/(\d) (?=\d{3}(?!\d))/g, "$1" + N).replace(/ (FCFA|%|m²|h\b)/g, N + "$1").replace(/ ([?:;»])/g, N + "$1").replace(/« /g, "«" + N).replace(/n° /g, "n°" + N);
  }
  function txt(s) { return esc(typo(s)); }
  function ico(id) { return '<svg class="i" aria-hidden="true"><use href="#' + id + '"/></svg>'; }

  function riche(s, D, m, f) {
    return txt(s).replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>").replace(/\[(\d)\]/g, function (_, n) {
      var src = f.src[n - 1], d = m.docs[src[0]];
      // Un lien et non un bouton : il suit le dernier mot, sans passer seul à la ligne.
      return '<a class="cite" href="#es-preuve" data-ref="' + (n - 1) + '" aria-label="' + D.source + " " + n + " : " + txt(d.t) + ", " + D.page + " " + src[1] + '">' + n + "</a>";
    });
  }

  function vueReponse(m, f, langue) {
    var D = MOTS[langue], h = "<p>" + riche(f.r, D, m, f) + "</p>";
    if (f.l) h += '<ol class="tl">' + f.l.map(function (x) { return "<li><time>" + txt(x[0]) + "</time><span>" + riche(x[1], D, m, f) + "</span></li>"; }).join("") + "</ol>";
    if (f.m) h += '<div class="es-large"><table><thead><tr>' + f.m[0].map(function (x) { return x ? '<th scope="col">' + txt(x) + "</th>" : "<td></td>"; }).join("") + "</tr></thead><tbody>" + f.m.slice(1).map(function (l) {
      return "<tr>" + l.map(function (x, k) { return k ? "<td>" + riche(x, D, m, f) + "</td>" : '<th scope="row">' + txt(x) + "</th>"; }).join("") + "</tr>";
    }).join("") + "</tbody></table></div>";
    return h;
  }

  /** Une page de document. « vus » : passages surlignés. */
  function vuePage(m, cle, page, vus, langue) {
    var D = MOTS[langue], d = m.docs[cle], k = 0;
    vus = vus || [];
    function marque(id, t) { return vus.indexOf(id) < 0 ? txt(t) : '<mark style="--k:' + k++ + '">' + txt(t) + "</mark>"; }
    var corps = d.p[page].map(function (b) {
      if (b[0] === "h") return '<p class="es-h">' + txt(b[1]) + "</p>"; // titre du document, pas de la page
      if (b[0] === "p") return "<p>" + marque(b[1], b[2]) + "</p>";
      return '<div class="es-large"><table><thead><tr>' + b[1].map(function (x) { return '<th scope="col">' + txt(x) + "</th>"; }).join("") + "</tr></thead><tbody>" + b[2].map(function (l) {
        var vu = vus.indexOf(l[0]) >= 0;
        return "<tr" + (vu ? ' class="vu" style="--k:' + k++ + '"' : "") + ">" + l.slice(1).map(function (x) { return "<td>" + txt(x) + "</td>"; }).join("") + "</tr>";
      }).join("") + "</tbody></table></div>";
    }).join("");
    return '<article class="es-feuille es-' + d.g + '" aria-label="' + txt(d.t) + ", " + D.page + " " + page + '"><header><span>' + txt(d.f) + "</span><span>" + D.page.charAt(0).toUpperCase() + D.page.slice(1) + " " + page + " " + D.sur + " " + d.n + "</span></header>" + '<div class="es-corps">' + corps + '</div><button type="button" class="es-entiere" hidden>' + D.entiere + "</button></article>";
  }

  /** La preuve : les onglets s'il y a plusieurs sources, puis la page ouverte au bon endroit. */
  function vuePreuve(m, f, ref, langue) {
    var D = MOTS[langue], s = f.src[ref];
    var tetes = f.src.length < 2 ? "" : '<div class="es-onglets">' + f.src.map(function (x, i) {
      return '<button type="button" data-ref="' + i + '" aria-pressed="' + (i === ref) + '"><b>' + (i + 1) + "</b>" + txt(m.docs[x[0]].t) + "</button>";
    }).join("") + "</div>";
    return tetes + '<p class="es-ici">' + ico("i-ici") + "<span>" + D.ici + ", " + D.page + " " + s[1] + "</span></p>" + vuePage(m, s[0], s[1], s[2], langue);
  }

  function vueDocs(m, ouvert) {
    return Object.keys(m.docs).map(function (cle) {
      var d = m.docs[cle];
      return '<li><button type="button" class="es-doc" data-doc="' + cle + '" aria-pressed="' + (cle === ouvert) + '"><span class="es-mini es-m-' + d.g + '" aria-hidden="true"><i></i><i></i><i></i><i></i><i></i></span><b>' + txt(d.t) + "</b><small>" + txt(d.s) + "</small></button></li>";
    }).join("");
  }
  function vueIdees(m, choisie, D) {
    var l = m.faits.filter(function (f) { return f.s; }).sort(function (a, b) { return a.s - b.s; }).map(function (f) { return f.q; });
    return l.concat(m.hors).map(function (q) {
      var piege = q === m.hors;
      return '<li><button type="button" data-q="' + txt(q) + '"' + (q === choisie ? ' aria-current="true"' : "") + ">" + ico(piege ? "i-vide" : "i-arrow") + "<span>" + txt(q) + (piege ? "<small>" + D.piege + "</small>" : "") + "</span></button></li>";
    }).join("");
  }
  function premier(m) { return m.faits.filter(function (f) { return f.s === 1; })[0]; }

  /** La carte entière, répondue à la première question : ce que voit un visiteur sans script (écrit dans la page par tools/site). */
  function vueCarte(m, langue) {
    var D = MOTS[langue], f = premier(m), n = 0;
    function titre(t, plus) { n++; return '<p class="es-titre"><b>' + n + "</b><span>" + t + "</span>" + (plus ? "<small>" + txt(plus) + "</small>" : "") + "</p>"; }
    return '<div class="es-gauche"><div class="es-docs">' + titre(D.docs, m.lieu) + '<ul class="es-pile">' + vueDocs(m, f.src[0][0]) + "</ul></div>" +
      '<div class="es-demande">' + titre(D.question) + '<form class="es-form"><input type="text" id="es-q" autocomplete="off" maxlength="160" enterkeyhint="search" aria-label="' + D.question + '" placeholder="' + D.ecrire + '" value="' + txt(f.q) + '"><button type="submit" aria-label="' + D.demander + '">' + ico("i-up") + "</button></form>" +
      '<p class="es-aide">' + D.idees + '</p><ul class="es-idees">' + vueIdees(m, f.q, D) + "</ul></div></div>" +
      '<div class="es-droite"><div class="es-reponse">' + titre(D.reponse) + '<div class="es-texte" aria-live="polite">' + vueReponse(m, f, langue) + "</div></div>" +
      '<div class="es-preuve" id="es-preuve">' + titre(D.preuve) + '<div class="es-page">' + vuePreuve(m, f, 0, langue) + "</div></div></div>";
  }
  /** Le lien vers la page du métier choisi, sous la carte. */
  function vueLien(m) { return m.page ? '<a href="' + m.page + '">' + txt(m.lien) + ico("i-arrow") + "</a>" : ""; }
  function vueMetiers(E, choisi) {
    return E.metiers.map(function (m) {
      return '<button type="button" data-metier="' + m.id + '" aria-pressed="' + (m.id === choisi) + '">' + ico(m.ico) + txt(m.nom) + "</button>";
    }).join("");
  }

  global.RagoriaEssai = { outils: { normer: normer, racine: racine, decouper: decouper, presque: presque, txt: txt, ico: ico, NEUTRES: NEUTRES }, chercher: chercher, vueCarte: vueCarte, vueMetiers: vueMetiers, vueLien: vueLien, vueReponse: vueReponse, vuePreuve: vuePreuve, vuePage: vuePage, MOTS: MOTS };
  if (typeof document === "undefined") return;

  /* ——— Faire vivre la carte ——— */
  var E = global.RAGORIA_ESSAI, bloc = document.getElementById("essai");
  if (!E || !bloc) return;
  var langue = E.langue, D = MOTS[langue];
  var carte = bloc.querySelector(".es-carte"), metiers = bloc.querySelector(".es-metiers");
  var calme = global.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var m = null, fait = null, minuteries = [], touche = false, jeton = 0;
  // Les pages de métier montrent la même carte, sans le choix du métier : leurs liens ramènent à l'accueil.
  var accueil = metiers ? "" : langue === "en" ? "/en/" : "/";
  function $(s) { return carte.querySelector(s); }
  function $$(s) { return Array.prototype.slice.call(carte.querySelectorAll(s)); }
  function plusTard(fn, ms) { minuteries.push(setTimeout(fn, ms)); }
  function stop() { minuteries.forEach(clearTimeout); minuteries = []; jeton++; }

  function choisirDoc(cle, trouve) {
    $$(".es-doc").forEach(function (b) {
      var oui = b.getAttribute("data-doc") === cle;
      b.setAttribute("aria-pressed", String(oui));
      b.classList.remove("lit");
      if (!trouve) b.classList.remove("trouve");
    });
  }
  function montrer(ref) {
    $(".es-page").innerHTML = vuePreuve(m, fait, ref, langue);
    choisirDoc(fait.src[ref][0], true);
    $$(".es-texte .cite").forEach(function (c) { c.classList.toggle("on", +c.getAttribute("data-ref") === ref); });
    cadrer();
  }
  // Petit écran : la page se montre à travers une fenêtre posée sur le passage ; un bouton la déplie.
  function cadrer() {
    var feuille = $(".es-feuille"), corps = $(".es-corps"), vu = corps && corps.querySelector("mark, .vu");
    if (!corps) return;
    var depasse = corps.scrollHeight > corps.clientHeight + 24;
    feuille.classList.toggle("coupee", depasse);
    $(".es-entiere").hidden = !depasse;
    if (!depasse) return;
    var y = vu ? Math.max(0, vu.getBoundingClientRect().top - corps.getBoundingClientRect().top + corps.scrollTop - 58) : 0;
    corps.scrollTop = y;
    feuille.classList.toggle("debut", corps.scrollTop < 8);
    feuille.classList.toggle("fin", corps.scrollTop + corps.clientHeight > corps.scrollHeight - 8);
  }
  function vide(texte) { $(".es-page").innerHTML = '<p class="es-vide">' + texte + "</p>"; choisirDoc(null); }

  function repondre(q, res) {
    carte.classList.remove("cherche");
    var zone = $(".es-texte");
    zone.classList.remove("venu"); void zone.offsetWidth; zone.classList.add("venu");
    fait = res.fait || null;
    if (fait) {
      $$(".es-doc").forEach(function (b) { b.classList.toggle("trouve", fait.src.some(function (s) { return s[0] === b.getAttribute("data-doc"); })); });
      zone.innerHTML = vueReponse(m, fait, langue);
      montrer(0);
      return;
    }
    $$(".es-doc").forEach(function (b) { b.classList.remove("trouve", "lit"); });
    if (res.bonjour) { zone.innerHTML = "<p>" + D.bonjour + "</p>"; vide(D.maisonPage); }
    else if (res.maison) { zone.innerHTML = "<p>" + D.maison.replace("#faq", (accueil || (langue === "en" ? "/en/" : "/")) + "?demander=" + encodeURIComponent(q) + "#faq") + "</p>"; vide(D.maisonPage); }
    else { zone.innerHTML = '<div class="es-hors">' + ico("i-vide") + "<p><strong>" + txt(D.horsTitre) + "</strong> " + txt(D.horsTexte) + "</p></div>"; vide(txt(D.horsPage)); }
  }

  /** Pose la question : les documents sont lus l'un après l'autre, puis la réponse et la page arrivent. */
  function demander(q, geste) {
    q = String(q).trim();
    if (!q) { $("#es-q").focus(); return; }
    stop();
    var res = chercher(m, q, langue), moi = jeton;
    $("#es-q").value = q;
    $$(".es-idees button").forEach(function (b) {
      if (b.getAttribute("data-q").replace(/\u00a0/g, " ") === q.replace(/\u00a0/g, " ")) b.setAttribute("aria-current", "true"); else b.removeAttribute("aria-current");
    });
    if (calme || res.bonjour || res.maison) { repondre(q, res); if (geste) venir(); return; }
    carte.classList.add("cherche");
    $(".es-texte").innerHTML = '<p class="es-lecture">' + D.lecture + "</p>";
    $$(".es-doc").forEach(function (b, i) {
      b.classList.remove("trouve", "lit"); b.setAttribute("aria-pressed", "false");
      plusTard(function () { b.classList.add("lit"); }, 60 + i * 260);
    });
    if (geste) venir();
    plusTard(function () { if (moi === jeton) repondre(q, res); }, 1150);
  }
  // Sur un petit écran, la réponse se trouve sous les questions proposées : la page s'y rend.
  function venir() {
    var r = $(".es-reponse").getBoundingClientRect(), bas = global.innerHeight;
    if (r.top > bas - 170 || r.top < 60) global.scrollBy({ top: r.top - Math.min(bas * 0.42, 300), behavior: calme ? "auto" : "smooth" });
  }

  function poser(id, question) {
    stop();
    m = E.metiers.filter(function (x) { return x.id === id; })[0] || E.metiers[0];
    fait = premier(m);
    carte.classList.remove("cherche");
    carte.innerHTML = vueCarte(m, langue);
    if (metiers) Array.prototype.slice.call(metiers.children).forEach(function (b) {
      var oui = b.getAttribute("data-metier") === m.id;
      b.setAttribute("aria-pressed", String(oui));
      if (oui && metiers.scrollWidth > metiers.clientWidth) metiers.scrollTo({ left: b.offsetLeft - (metiers.clientWidth - b.offsetWidth) / 2, behavior: calme ? "auto" : "smooth" });
    });
    bloc.setAttribute("data-metier", m.id);
    var lien = bloc.querySelector(".es-lien");
    if (lien) lien.innerHTML = (metiers ? vueLien(m) : "") + '<button type="button" class="es-envoi">' + ico("i-envoi") + "<span>" + D.envoyer + "</span></button>";
    // Le formulaire d'accès proposera le même métier (download.js), si la personne l'a choisi.
    if (touche || voulu) global.RAGORIA_PROFIL = m.profil;
    montrer(0);
    $$(".es-doc").forEach(function (b) { if (fait.src.some(function (s) { return s[0] === b.getAttribute("data-doc"); })) b.classList.add("trouve"); });
    if (question) demander(question);
  }

  if (metiers) metiers.addEventListener("click", function (e) {
    var b = e.target.closest("[data-metier]");
    if (!b) return;
    touche = true;
    var id = b.getAttribute("data-metier");
    poser(id);
    if (!calme) demander(fait.q);
    try { history.replaceState(null, "", location.pathname + "?metier=" + id + location.hash); } catch (err) { /* page ouverte hors du site */ }
  });
  // Envoyer l'exemple ouvert : la personne qui reçoit le lien tombe sur le même métier et la même question.
  bloc.addEventListener("click", function (e) {
    var b = e.target.closest(".es-envoi");
    if (!b) return;
    var u = new URL(metiers ? (langue === "en" ? "/en/" : "/") : location.pathname, location.origin);
    if (metiers) u.searchParams.set("metier", m.id);
    if (fait && fait !== premier(m)) u.searchParams.set("question", fait.q);
    function copie() {
      if (!navigator.clipboard) return;
      navigator.clipboard.writeText(u.href).then(function () { b.lastChild.textContent = D.envoye; setTimeout(function () { b.lastChild.textContent = D.envoyer; }, 2200); }, function () { /* copie refusée : le lien reste dans la barre d'adresse */ });
    }
    if (navigator.share) navigator.share({ title: "Ragoria", text: D.message, url: u.href }).catch(function (err) { if (err && err.name !== "AbortError") copie(); });
    else copie();
  });
  carte.addEventListener("submit", function (e) { e.preventDefault(); touche = true; var c = $("#es-q"); demander(c.value, true); c.blur(); });
  carte.addEventListener("focusin", function (e) { if (e.target.id === "es-q") { touche = true; stop(); carte.classList.remove("cherche"); e.target.select(); } });
  carte.addEventListener("click", function (e) {
    if (e.target.closest(".es-entiere")) { $(".es-feuille").classList.add("entiere"); $(".es-feuille").classList.remove("coupee"); $(".es-entiere").hidden = true; return; }
    var idee = e.target.closest(".es-idees button"), ref = e.target.closest("[data-ref]"), doc = e.target.closest("[data-doc]");
    if (idee) { touche = true; demander(idee.getAttribute("data-q").replace(/\u00a0/g, " "), true); }
    else if (ref && fait) {
      e.preventDefault();
      touche = true; montrer(+ref.getAttribute("data-ref"));
      var page = $(".es-preuve").getBoundingClientRect();
      if (ref.classList.contains("cite") && page.top > global.innerHeight - 160) $(".es-preuve").scrollIntoView({ block: "start", behavior: calme ? "auto" : "smooth" });
    } else if (doc) {
      touche = true; stop(); carte.classList.remove("cherche");
      var cle = doc.getAttribute("data-doc"), p = Object.keys(m.docs[cle].p)[0];
      $(".es-page").innerHTML = '<p class="es-ici es-libre">' + ico("i-file") + "<span>" + D.libre + "</span></p>" + vuePage(m, cle, p, [], langue);
      cadrer();
      choisirDoc(cle, true);
      var pr = $(".es-preuve").getBoundingClientRect();
      if (pr.top > global.innerHeight - 160) $(".es-preuve").scrollIntoView({ block: "start", behavior: calme ? "auto" : "smooth" });
    }
  });

  // Lien envoyé à une personne : ?metier=notaire ouvre l'exemple de son métier, ?question=… pose la sienne.
  var voulu = null, posee = null;
  try { var u = new URLSearchParams(location.search); voulu = metiers && E.metiers.filter(function (x) { return x.id === u.get("metier"); }).length ? u.get("metier") : null; posee = (u.get("question") || "").slice(0, 160); } catch (err) { /* navigateur ancien */ }
  poser(voulu || bloc.getAttribute("data-metier"), posee);
  if (!metiers) global.RAGORIA_PROFIL = m.profil;

  /* ——— « Et avec un document à vous ? » (ADR-0132) : le lecteur n'est chargé que pour qui touche « Choisir un fichier » ou dépose
     un document. ——— */
  var votre = document.getElementById("votre"), champ = document.getElementById("votre-fichier"), lecteur = null;
  function chargerLecteur() {
    lecteur = lecteur || new Promise(function (ok, non) {
      var s = document.createElement("script");
      s.src = votre.getAttribute("data-script"); s.onload = ok; s.onerror = non;
      document.head.appendChild(s);
    });
    return lecteur;
  }
  function lireVotre(fichier) {
    if (!fichier) return;
    var depot = votre.querySelector(".vo-depot"), etat = votre.querySelector(".vo-etat");
    function ecrire(texte) { etat.textContent = texte; etat.hidden = false; }
    function dire(texte) { champ.value = ""; depot.classList.remove("lit"); ecrire(texte); }
    chargerLecteur();
    depot.classList.add("lit");
    ecrire(fichier.name); // sur un réseau lent, le choix se voit tout de suite
    lecteur.then(function () {
      if (global.RagoriaVotre) global.RagoriaVotre.prendre(fichier); else dire(D.ancien); // un vieux navigateur n'a pas su lire le script
    }, function () { lecteur = null; dire(D.panne); });
  }
  if (votre && champ) {
    champ.addEventListener("change", function () { lireVotre(champ.files[0]); });
    // Le choix du fichier prend quelques secondes : le lecteur arrive pendant ce temps.
    champ.addEventListener("click", function () { chargerLecteur().then(function () { if (global.RagoriaVotre) global.RagoriaVotre.precharger(); }, function () { lecteur = null; }); }, { once: true });
    ["dragenter", "dragover", "dragleave", "drop"].forEach(function (nom) {
      votre.addEventListener(nom, function (e) {
        if (!e.dataTransfer || Array.prototype.indexOf.call(e.dataTransfer.types, "Files") < 0) return;
        e.preventDefault();
        votre.classList.toggle("dessus", nom === "dragenter" || nom === "dragover");
        if (nom === "drop") lireVotre(e.dataTransfer.files[0]);
      });
    });
  }

  var largeur = global.innerWidth;
  global.addEventListener("resize", function () { if (global.innerWidth !== largeur) { largeur = global.innerWidth; if ($(".es-feuille")) { $(".es-feuille").classList.remove("coupee"); cadrer(); } } });

  // Une seule fois, quand la carte arrive à l'écran : la première question se pose toute seule, pour montrer le geste.
  function montrerUneFois() {
    if (touche || calme || posee) return;
    // La carte de l'assistant est devant : l'essai se montre quand elle s'est rangée (assistant.js).
    if (document.documentElement.classList.contains("as-carte")) { document.addEventListener("ragoria:libre", function () { plusTard(montrerUneFois, 400); }, { once: true }); return; }
    var champ = $("#es-q"), q = fait.q, i = 0, moi = jeton;
    champ.value = "";
    (function lettre() {
      if (touche || moi !== jeton) return;
      i += 2; champ.value = q.slice(0, i);
      if (i < q.length) plusTard(lettre, 28); else plusTard(function () { if (!touche) demander(q); }, 260);
    })();
  }
  if (!calme && "IntersectionObserver" in global) {
    var vue = new IntersectionObserver(function (l) {
      if (!l[0].isIntersecting) return;
      vue.disconnect();
      if (global.RagoriaApresOuverture) global.RagoriaApresOuverture(function () { plusTard(montrerUneFois, 500); }); else plusTard(montrerUneFois, 500);
    }, { threshold: 0.35 });
    vue.observe(carte);
  }
})(typeof window === "undefined" ? globalThis : window);
