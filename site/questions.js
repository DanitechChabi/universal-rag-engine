// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
/* Le site répond aux questions qu'on se pose sur lui (ADR-0128) : la réponse, puis la phrase du site qui le dit, ouverte et
   surlignée. Tout se passe dans la page ; une question ne part que si la personne choisit de l'envoyer. */
(function (global) {
  "use strict";
  var O = global.RagoriaEssai.outils;

  /** Les fiches qui répondent à la question, la meilleure d'abord : [{ f, note }]. Vide : le site n'en parle pas. */
  function chercher(Q, question) {
    var langue = Q.langue;
    function mots(t) {
      // « M-Files » est un seul nom ; « on utilise » ne parle pas des utilisateurs ; une lettre seule (« c’est ») ne dit rien.
      return O.decouper(String(t).replace(/\bm[\s-]?files\b/gi, "mfiles").replace(/\bmots? de passe\b/gi, "motdepasse").replace(/\b(?:on|nous|vous|j[’'])\s*utilis\w+/gi, " "), langue).filter(function (m) { return m.length > 1 && m !== "ca"; });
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
    var inconnus = 0, racines = {}, demande = mots(question);
    if (demande.some(function (m) { return Q.hors.indexOf(O.racine(m, langue)) >= 0; })) return [];
    demande.forEach(function (m) {
      var r = O.racine(m, langue);
      if (!Q.poids[r] && m.length >= 5) { // faute de frappe ; la première lettre est presque toujours la bonne
        var proche = Object.keys(Q.ecrits).filter(function (x) { return x[0] === m[0] && O.presque(m, x); })[0];
        if (proche) r = O.racine(proche, langue);
      }
      if (Q.poids[r]) racines[r] = 1;
      else if (m.length >= 4 && Q.neutres.indexOf(r) < 0) inconnus++;
    });
    return Q.fiches.map(function (f) {
      var note = 0;
      Object.keys(racines).forEach(function (r) { if (f.mots[r]) note += f.mots[r] * Q.poids[r]; });
      return { f: f, note: note - 0.9 * inconnus };
    }).filter(function (x) { return x.note >= (demande.length < 3 ? 1.5 : 1.9); }).sort(function (a, b) { return b.note - a.note; });
  }

  /** L'adresse de la phrase : le navigateur l'ouvre et la surligne. À défaut, la partie de la page. */
  function adresse(s, surligne) {
    var codee = encodeURIComponent(s[2]).replace(/-/g, "%2D");
    return s[0] + (surligne ? "#" + (s[3] || "") + ":~:text=" + codee : s[3] ? "#" + s[3] : "");
  }

  global.RagoriaQuestions = { chercher: chercher, adresse: adresse };
  if (typeof document === "undefined") return;

  var form = document.querySelector(".fq"), rep = document.querySelector(".fq-rep");
  if (!form || !rep) return;
  var EN = document.documentElement.lang === "en", champ = form.querySelector("input"), arrivee = Date.now(), chargement = null;
  var T = EN
    ? { ici: "It is written here", aussi: "See also", vide: "This site does not answer that question yet.", invite: "Send it to us as it is, or write to us to get a reply.", envoyer: "Send this question", ecrire: "Write to the team", note: "Sent without your name or address.", merci: "Thank you. We have your question.", panne: "It could not be sent. You can write to read.archicorp@gmail.com.", objet: "A question about Ragoria", bonjour: "Hello. What would you like to know about Ragoria?" }
    : { ici: "C’est écrit ici", aussi: "Voir aussi", vide: "Ce site ne répond pas encore à cette question.", invite: "Envoyez-la telle quelle, ou écrivez-nous pour recevoir une réponse.", envoyer: "Envoyer cette question", ecrire: "Écrire à l’équipe", note: "Envoyée sans votre nom ni votre adresse.", merci: "Merci. Nous avons votre question.", panne: "L’envoi n’a pas marché. Vous pouvez écrire à read.archicorp@gmail.com.", objet: "Une question sur Ragoria", bonjour: "Bonjour. Que voulez-vous savoir sur Ragoria ?" };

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
    if (!trouves.length) {
      rep.innerHTML = '<p class="fq-r">' + T.vide + "</p><p>" + T.invite + '</p><div class="fq-btns"><button type="button" class="btn btn-ink" data-envoi>' + T.envoyer + '</button><a class="btn btn-line" href="mailto:read.archicorp@gmail.com?subject=' + encodeURIComponent(T.objet) + "&amp;body=" + encodeURIComponent(question) + '">' + T.ecrire + "</a></div><small>" + T.note + "</small>";
      rep.setAttribute("data-question", question);
      return;
    }
    var f = trouves[0].f, autres = trouves.slice(1, 3).filter(function (x) { return x.note > trouves[0].note * 0.45; });
    rep.innerHTML = '<p class="fq-r">' + gras(f.r) + '</p><a class="fq-page" href="' + O.txt(adresse(f.s, "fragmentDirective" in document)) + '"><span class="fq-ici">' + O.ico("i-ici") + T.ici + "</span><span class=\"fq-feuille\"><small>" + O.txt(f.s[1]) + "</small><mark>" + O.txt(f.s[2]) + "</mark></span></a>" +
      (autres.length ? '<p class="fq-aussi"><span>' + T.aussi + "</span>" + autres.map(function (x) { return '<button type="button" data-q="' + O.txt(x.f.q) + '">' + O.txt(x.f.q) + "</button>"; }).join("") + "</p>" : "");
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
    var b = e.target.closest("[data-q]"), envoi = e.target.closest("[data-envoi]"), lien = e.target.closest(".fq-page");
    if (b) demander(b.getAttribute("data-q"));
    if (envoi) {
      envoi.disabled = true;
      fetch("/api/avis", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ page: EN ? "/en/" : "/", clair: false, depuis_ms: Date.now() - arrivee, texte: "Question : " + rep.getAttribute("data-question") }) })
        .then(function (r) { if (!r.ok) throw new Error(r.status); rep.innerHTML = '<p class="fq-r">' + T.merci + "</p>"; })
        .catch(function () { rep.innerHTML = "<p>" + T.panne + "</p>"; });
    }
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
