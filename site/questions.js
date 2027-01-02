// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
/* Le site répond aux questions qu'on se pose sur lui (ADR-0128) : la réponse, puis la phrase du site qui le dit, ouverte et
   surlignée. Tout se passe dans la page ; sans réponse, l'assistant prend la suite (ADR-0135). */
(function (global) {
  "use strict";
  var O = global.RagoriaEssai.outils;

  /** Les fiches qui répondent à la question, la meilleure d'abord : [{ f, dite, note, part }]. Vide : le site n'en parle pas.
      `dite` : la tournure même de la question la désigne. `part` : ce qu'elle explique de la question, de 0 à 1 ; quelques mots en
      commun ne suffisent pas à répondre (voir sure). */
  function chercher(Q, question) {
    question = String(question);
    var langue = Q.langue;
    function mots(t) {
      // « M-Files » est un seul nom ; « on utilise » ne parle pas des utilisateurs ; une lettre seule (« c’est ») ne dit rien.
      return O.decouper(String(t).replace(/\bm[\s-]?files\b/gi, "mfiles").replace(/\bmots? de passe\b/gi, "motdepasse").replace(/\b(?:on|nous|vous|j[’'])\s*utilis\w+/gi, " "), langue).filter(function (m) { return m.length > 1 && !/^(?:ca|quand|when|depuis|since|temps|time|fait|faites|faire|fais)$/.test(m); });
    }
    if (!Q.poids) {
      // Un mot qui mène à peu de fiches compte plus qu'un mot qu'on trouve partout.
      Q.poids = Object.create(null);
      Q.ecrits = Object.create(null); // les mots entiers, pour reconnaître une faute de frappe
      Q.fiches.forEach(function (f) {
        f.mots = Object.create(null);
        mots(f.q).forEach(function (m) { f.mots[O.racine(m, langue)] = 0.45; Q.ecrits[m] = 1; });
        mots(f.k).forEach(function (m) { f.mots[O.racine(m, langue)] = 1; Q.ecrits[m] = 1; });
        Object.keys(f.mots).forEach(function (r) { Q.poids[r] = (Q.poids[r] || 0) + 1; });
      });
      Object.keys(Q.poids).forEach(function (r) { Q.poids[r] = Math.log(1 + Q.fiches.length / Q.poids[r]); });
      Q.neutres = O.NEUTRES[langue].concat("temps prend minutes heures vieux vieille ancien anciens lente lent marcher beaucoup existe place time take takes minutes hours old slow lot".split(" ")).map(function (m) { return O.racine(m, langue); });
      Q.hors = mots(Q.absents).map(function (m) { return O.racine(m, langue); });
    }
    // Une tournure vaut mieux que des mots : « vous lisez mes documents » ne demande pas quels fichiers Ragoria sait lire.
    function plat(t) { return t.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/[^a-z0-9$%œ]+/g, " ").trim(); }
    var dit = plat(question);
    if (Q.ailleurs && Q.ailleurs.test(dit)) return [];
    var inconnus = 0, racines = {}, entier = 0, demande = mots(question);
    if (demande.some(function (m) { return Q.hors.indexOf(O.racine(m, langue)) >= 0; })) return [];
    demande.forEach(function (m) {
      var r = O.racine(m, langue);
      if (!Q.poids[r] && m.length >= 5) { // faute de frappe ; la première lettre est presque toujours la bonne
        var proche = Object.keys(Q.ecrits).filter(function (x) { return x[0] === m[0] && O.presque(m, x); })[0];
        if (proche) r = O.racine(proche, langue);
      }
      var neutre = Q.neutres.indexOf(r) >= 0;
      if (Q.poids[r]) { if (!racines[r]) entier += (racines[r] = Q.poids[r] * (neutre ? 0.35 : 1)); }
      else if (m.length >= 4 && !neutre) { inconnus++; entier += 3; }
    });
    return Q.fiches.map(function (f) {
      var dite = Boolean(f.p && f.p.test(dit)) || dit === (f.dit = f.dit || plat(f.q)), note = 0, part = 0;
      Object.keys(racines).forEach(function (r) { if (f.mots[r]) { note += f.mots[r] * Q.poids[r]; part += f.mots[r] * racines[r]; } });
      return { f: f, dite: dite, note: note - 0.9 * inconnus, part: dite ? 1 : entier ? part / entier : 0 };
    }).filter(function (x) { return x.dite || x.note >= (demande.length < 3 ? 1.5 : 1.9); }).sort(function (a, b) { return b.dite - a.dite || b.note - a.note; });
  }

  /** L'adresse de la phrase : le navigateur l'ouvre et la surligne. À défaut, la partie de la page. */
  function adresse(s, surligne) {
    var codee = encodeURIComponent(s[2]).replace(/-/g, "%2D");
    return s[0] + (surligne ? "#" + (s[3] || "") + ":~:text=" + codee : s[3] ? "#" + s[3] : "");
  }

  /** Celles qu'on propose à côté de la réponse : assez proches, deux au plus. */
  function voisines(l) { return l.slice(1, 3).filter(function (x) { return x.dite || x.note > Math.max(2.2, l[0].note * 0.5); }); }
  /** Assez sûre pour répondre seule : elle explique au moins la moitié, ou presque, de ce qui est demandé. */
  function sure(l) { return Boolean(l.length && l[0].part >= 0.45); }

  global.RagoriaQuestions = { chercher: chercher, sure: sure, voisines: voisines, adresse: adresse };
  if (typeof document === "undefined") return;

  var form = document.querySelector(".fq"), rep = document.querySelector(".fq-rep");
  if (!form || !rep) return;
  var EN = document.documentElement.lang === "en", champ = form.querySelector("input"), chargement = null;
  var T = EN
    ? { ici: "It is written here", aussi: "See also", vide: "There is no ready answer to that question.", invite: "Dossi, our AI assistant, can look through the whole site. The team can answer you too, within 24 hours.", assistant: "Ask Dossi", personne: "Write to the team", aide: "/en/assistance/", panne: "The answers could not be loaded. Check your connection, then try again.", bonjour: "Hello. What would you like to know about Ragoria?" }
    : { ici: "C’est écrit ici", aussi: "Voir aussi", vide: "Cette question n’a pas de réponse toute prête.", invite: "Dossi, notre assistante IA, peut chercher dans tout le site. L’équipe peut aussi vous répondre, sous 24 heures.", assistant: "Demander à Dossi", personne: "Écrire à l’équipe", aide: "/assistance/", panne: "Les réponses ne se sont pas chargées. Vérifiez votre connexion, puis réessayez.", bonjour: "Bonjour. Que voulez-vous savoir sur Ragoria ?" };

  // Les réponses ne se chargent que si quelqu'un s'approche du champ.
  function charger() {
    return chargement || (chargement = new Promise(function (ok, non) {
      var s = document.createElement("script");
      s.src = form.getAttribute("data-src");
      s.onload = function () { ok(global.RAGORIA_QUESTIONS); };
      s.onerror = function () { chargement = null; non(); };
      document.head.appendChild(s);
    }));
  }
  champ.addEventListener("focus", function () { charger().catch(function () { /* nouvel essai à l'envoi */ }); }, { once: true });

  function gras(s) { return O.txt(s).replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>"); }
  function montrer(question, trouves) {
    rep.hidden = false;
    form.classList.add("fq-pose"); // la réponse vient juste sous le champ
    function boutons(l) { return l.length ? '<p class="fq-aussi"><span>' + T.aussi + "</span>" + l.map(function (x) { return '<button type="button" data-q="' + O.txt(x.f.q) + '">' + O.txt(x.f.q) + "</button>"; }).join("") + "</p>" : ""; }
    if (!sure(trouves)) {
      rep.innerHTML = '<p class="fq-r">' + T.vide + "</p><p>" + T.invite + "</p>" + boutons(trouves.slice(0, 2)) + '<div class="fq-btns"><a class="btn btn-ink" href="' + T.aide + '" data-assistant data-question="' + O.txt(question) + '">' + T.assistant + '</a><a class="btn btn-line" href="' + T.aide + '" data-assistant="personne">' + T.personne + "</a></div>";
      return;
    }
    var f = trouves[0].f;
    rep.innerHTML = '<p class="fq-r">' + gras(f.r) + '</p><a class="fq-page" href="' + O.txt(adresse(f.s, "fragmentDirective" in document)) + '"><span class="fq-ici">' + O.ico("i-ici") + T.ici + "</span><span class=\"fq-feuille\"><small>" + O.txt(f.s[1]) + "</small><mark>" + O.txt(f.s[2]) + "</mark></span></a>" +
      boutons(voisines(trouves));
  }
  function demander(question, defiler) {
    question = String(question || "").trim().slice(0, 160);
    if (!question) { champ.focus(); return; }
    champ.value = question;
    if (/^(?:bonjour|bonsoir|salut|coucou|merci|hello|hi|hey|good \w+|thanks?(?: you)?)[\s.,!?]*$/i.test(question)) { rep.hidden = false; rep.innerHTML = '<p class="fq-r">' + T.bonjour + "</p>"; return; }
    charger().then(function (Q) {
      montrer(question, chercher(Q, question));
      if (defiler) form.scrollIntoView({ block: "center" });
    }, function () { rep.hidden = false; rep.innerHTML = "<p>" + T.panne + "</p>"; });
  }
  global.RagoriaQuestions.demander = demander;

  form.addEventListener("submit", function (e) {
    e.preventDefault();
    if (global.matchMedia("(pointer: coarse)").matches) champ.blur(); // le clavier du téléphone cachait la réponse
    demander(champ.value, true);
  });
  // « Votre question porte sur le logiciel : voir la réponse », sous l'essai : sans recharger la page.
  document.addEventListener("click", function (e) {
    var a = e.target.closest('a[href*="?demander="]');
    if (!a || a.pathname !== location.pathname) return;
    e.preventDefault();
    demander(new URLSearchParams(a.search).get("demander"), true);
  });
  form.addEventListener("click", function (e) { var b = e.target.closest("[data-q]"); if (b) demander(b.getAttribute("data-q")); });
  rep.addEventListener("click", function (e) {
    var b = e.target.closest("[data-q]"), lien = e.target.closest(".fq-page");
    if (b) demander(b.getAttribute("data-q"));
    if (lien && lien.pathname === location.pathname) { // la phrase est sur cette page : on la montre ici
      var phrase = lien.querySelector("mark").textContent.replace(/\s+/g, " "), cible = null;
      Array.prototype.forEach.call(document.querySelectorAll("main p, main li, main small, main summary, main span, main td, main b, main div.offre-prix"), function (el) {
        if (!rep.contains(el) && el.textContent.replace(/\s+/g, " ").indexOf(phrase) >= 0) cible = el; // le plus précis vient en dernier
      });
      if (!cible) return;
      e.preventDefault();
      var pli = cible.closest("details");
      if (pli) pli.open = true;
      Array.prototype.forEach.call(document.querySelectorAll(".fq-vu"), function (x) { x.classList.remove("fq-vu"); });
      cible.classList.add("fq-vu");
      cible.scrollIntoView({ block: "center", behavior: global.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
    }
  });

  // Une question arrivée d'une autre page : /?demander=Combien ça coûte
  var venue = new URLSearchParams(location.search).get("demander");
  if (venue) (global.RagoriaApresOuverture || function (fn) { fn(); })(function () { demander(venue, true); });
})(typeof window === "undefined" ? globalThis : window);
