// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
/* Ragoria · interactions du site vitrine (sans bibliothèque).
   Le formulaire de téléchargement et de démonstration est géré par download.js. */
(function () {
  "use strict";

  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  var reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var body = document.body;
  var EN = document.documentElement.lang === "en";

  /* Ouverture (ADR-0112) : une fois par visite. La feuille de style la joue et la lève ; ici, la suite de la page
     l'attend, et un geste la passe. */
  var introReady = !body.classList.contains("intro-on"), introWaiters = [];
  function whenIntroDone(fn) { if (introReady) fn(); else introWaiters.push(fn); }
  window.RagoriaApresOuverture = whenIntroDone; // essai.js attend aussi la fin de l'ouverture
  function endIntro() {
    if (introReady) return;
    introReady = true;
    try { sessionStorage.setItem("ragoria.intro", "1"); } catch (e) { /* stockage indisponible */ }
    body.classList.add("intro-done");
    introWaiters.splice(0).forEach(function (fn) { fn(); });
  }
  if (!introReady) {
    var opening = $(".ouverture"), lift = opening && opening.getAnimations ? opening.getAnimations()[0] : null;
    if (!lift) endIntro();
    else {
      lift.finished.then(endIntro, endIntro);
      opening.addEventListener("click", endIntro);
      document.addEventListener("keydown", endIntro, { once: true });
    }
  }

  /* Scènes animées : chaque trait se dessine à son tour, puis la scène vit tant qu'elle est visible */
  var scenes = $$(".scene");
  scenes.forEach(function (sc) { $$(".s", sc).forEach(function (p, i) { p.style.transitionDelay = (i * 0.07).toFixed(2) + "s"; }); });
  function sceneClock(sc, run) {
    if (!sc.pauseAnimations) return;
    if (run) { sc.setCurrentTime(0); sc.unpauseAnimations(); } else { sc.pauseAnimations(); }
  }
  scenes.forEach(function (sc) { sceneClock(sc, false); });
  if (reduce || !("IntersectionObserver" in window)) {
    scenes.forEach(function (sc) {
      sc.classList.add("on");
      if (reduce && sc.setCurrentTime) { sc.setCurrentTime(3.1); } else { sceneClock(sc, true); }
    });
  } else {
    var so = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) {
        e.target.classList.toggle("on", e.isIntersecting);
        sceneClock(e.target, e.isIntersecting);
      });
    }, { rootMargin: "0px 0px -10% 0px", threshold: 0.3 });
    scenes.forEach(function (sc) { so.observe(sc); });
  }

  /* Navigation : la barre et ses menus sont dans menu.js ; ici, le lien de la partie qu'on lit. */
  var links = $$(".nav-links a"), produit = $('.nav-drop[aria-controls="mega-produit"]');
  if ("IntersectionObserver" in window) {
    var byId = {}, PRODUIT = ["fonctionnement", "difference", "analyses", "produit", "application", "sources"];
    links.forEach(function (a) { var h = a.getAttribute("href"); if (h.charAt(0) === "#") byId[h.slice(1)] = a; });
    var spy = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) {
        if (!e.isIntersecting) return;
        links.forEach(function (a) { a.classList.remove("active"); a.removeAttribute("aria-current"); });
        var a = byId[e.target.id];
        if (a) { a.classList.add("active"); a.setAttribute("aria-current", "true"); }
        if (produit) produit.classList.toggle("active", PRODUIT.indexOf(e.target.id) >= 0);
      });
    }, { rootMargin: "-45% 0px -50% 0px" });
    $$("main > section[id]").forEach(function (s) { spy.observe(s); });
  }

  /* Apparition douce des blocs */
  var reveals = $$(".reveal");
  if (reduce || !("IntersectionObserver" in window)) {
    reveals.forEach(function (el) { el.classList.add("in"); });
  } else {
    var ro = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) {
        if (!e.isIntersecting) return;
        var el = e.target, siblings = el.parentNode ? $$(":scope > .reveal", el.parentNode) : [];
        var idx = Math.max(0, siblings.indexOf(el));
        el.style.transitionDelay = Math.min(idx, 5) * 70 + "ms";
        el.classList.add("in");
        ro.unobserve(el);
      });
    }, { rootMargin: "0px 0px -8% 0px", threshold: 0.08 });
    reveals.forEach(function (el) { ro.observe(el); });
  }

  /* Traits dessinés à la main */
  var NS = "http://www.w3.org/2000/svg";
  var MARKS = {
    underline: { vb: "0 0 200 20", d: ["M3 12 C 46 5, 120 3, 197 8", "M18 17 C 70 12, 132 12, 182 14"] },
    circle: { vb: "0 0 200 80", d: ["M34 10 C 90 0, 186 4, 196 36 C 204 70, 70 84, 16 62 C -6 46, 16 14, 78 7"] },
    ring: { vb: "0 0 60 60", d: ["M33 6 C 50 7, 56 22, 54 34 C 52 48, 38 56, 26 54 C 12 52, 5 40, 7 27 C 9 14, 20 6, 36 8"] },
    highlight: { vb: "0 0 200 30", d: ["M4 17 C 52 13, 132 12, 196 15", "M10 21 C 70 18, 130 18, 190 19"] },
    scribble: { vb: "0 0 200 20", d: ["M2 11 C 10 3, 20 3, 28 10 S 46 17, 54 10 S 72 3, 80 10 S 98 17, 106 10 S 124 3, 132 10 S 150 17, 158 10 S 176 3, 184 10 S 196 14, 198 9"] },
    box: { vb: "0 0 200 80", d: ["M10 9 C 70 5, 140 4, 193 7 C 196 30, 195 52, 192 73 C 130 76, 66 77, 9 74 C 5 52, 6 30, 7 12 C 30 8, 52 6, 70 6"] }
  };
  $$(".hand[data-mark]").forEach(function (el) {
    var m = MARKS[el.getAttribute("data-mark")];
    if (!m) return;
    var svg = document.createElementNS(NS, "svg");
    svg.setAttribute("class", "mark mark-" + el.getAttribute("data-mark"));
    svg.setAttribute("viewBox", m.vb);
    svg.setAttribute("preserveAspectRatio", "none");
    svg.setAttribute("aria-hidden", "true");
    m.d.forEach(function (d) {
      var path = document.createElementNS(NS, "path");
      path.setAttribute("d", d);
      path.setAttribute("pathLength", "1");
      svg.appendChild(path);
    });
    el.appendChild(svg);
  });

  /* Les mots du titre d'en-tête montent un par un */
  var heroTitle = $(".hero-title"), heroCopy = $(".hero-copy");
  if (heroTitle && !reduce) {
    var wi = 0;
    Array.prototype.slice.call(heroTitle.childNodes).forEach(function (node) {
      if (node.nodeType === 3) {
        var frag = document.createDocumentFragment();
        node.textContent.split(/(\s+)/).forEach(function (part) {
          if (!part) return;
          if (/^\s+$/.test(part)) { frag.appendChild(document.createTextNode(part)); return; }
          var w = document.createElement("span");
          w.className = "w"; w.style.setProperty("--i", wi++); w.textContent = part;
          frag.appendChild(w);
        });
        heroTitle.replaceChild(frag, node);
      } else if (node.nodeType === 1) {
        var wrap = document.createElement("span");
        wrap.className = "w"; wrap.style.setProperty("--i", wi++);
        heroTitle.replaceChild(wrap, node); wrap.appendChild(node);
      }
    });
  }
  function draw(el, delay) { setTimeout(function () { el.classList.add("drawn"); }, delay || 0); }
  var heroHand = heroTitle ? $(".hand", heroTitle) : null;
  var heroDoodles = $$(".hero-doodles .doodle, .hero-copy .doodle");

  /* Coches dessinées dans les listes */
  $$(".ticks li").forEach(function (li) {
    var svg = document.createElementNS(NS, "svg");
    svg.setAttribute("class", "tick-draw");
    svg.setAttribute("viewBox", "0 0 20 20");
    svg.setAttribute("aria-hidden", "true");
    var path = document.createElementNS(NS, "path");
    path.setAttribute("d", "M3 10.5 C 5 12, 6.5 13.5, 8 15.5 C 10.5 11, 13.5 7, 17.5 3.5");
    path.setAttribute("pathLength", "1");
    svg.appendChild(path);
    li.insertBefore(svg, li.firstChild);
  });
  var tickLists = $$(".ticks");
  if (reduce || !("IntersectionObserver" in window)) {
    tickLists.forEach(function (ul) { ul.classList.add("ticked"); });
  } else {
    var tio = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) {
        if (!e.isIntersecting) return;
        $$("li", e.target).forEach(function (li, i) { li.style.setProperty("--k", i); });
        setTimeout(function () { e.target.classList.add("ticked"); }, 250);
        tio.unobserve(e.target);
      });
    }, { rootMargin: "0px 0px -12% 0px", threshold: 0.3 });
    tickLists.forEach(function (ul) { tio.observe(ul); });
  }
  if (reduce) {
    $$(".hand, .doodle").forEach(function (el) { el.classList.add("drawn"); });
  } else {
    whenIntroDone(function () {
      if (heroTitle) heroTitle.classList.add("go");
      if (heroCopy) heroCopy.classList.add("go");
      if (heroHand) draw(heroHand, 900);
      heroDoodles.forEach(function (d, i) { draw(d, d.classList.contains("hero-arrow") ? 1700 : 700 + i * 350); });
    });
    var others = $$(".hand, .doodle").filter(function (el) { return el !== heroHand && heroDoodles.indexOf(el) < 0; });
    if ("IntersectionObserver" in window) {
      var dro = new IntersectionObserver(function (entries) {
        entries.forEach(function (e) {
          if (!e.isIntersecting) return;
          var el = e.target, li = el.closest(".trois li");
          var step = li ? Array.prototype.indexOf.call(li.parentNode.children, li) : 0;
          draw(el, 350 + step * 260 + (el.classList.contains("flow-arrow") ? 180 : 0));
          dro.unobserve(el);
        });
      }, { rootMargin: "0px 0px -15% 0px", threshold: 0.4 });
      others.forEach(function (el) { dro.observe(el); });
    } else {
      others.forEach(function (el) { el.classList.add("drawn"); });
    }
  }

  /* Les traits se retracent quand on passe sur le titre */
  if (!reduce) {
    $$(".hand").forEach(function (el) {
      var host = el.closest("h1, h2, li") || el;
      host.addEventListener("mouseenter", function () {
        if (!el.classList.contains("drawn") || el.dataset.busy) return;
        el.dataset.busy = "1";
        el.classList.remove("drawn");
        void el.getBoundingClientRect();
        requestAnimationFrame(function () {
          el.classList.add("drawn");
          setTimeout(function () { delete el.dataset.busy; }, 1300);
        });
      });
    });
  }

  /* Onglets accessibles (flèches, Début, Fin) */
  function tabs(list, onSelect) {
    var items = $$('[role="tab"]', list);
    function select(i, focus) {
      items.forEach(function (t, k) {
        t.setAttribute("aria-selected", String(k === i));
        t.tabIndex = k === i ? 0 : -1;
      });
      if (focus) items[i].focus();
      onSelect(i);
    }
    items.forEach(function (t, k) {
      t.tabIndex = t.getAttribute("aria-selected") === "true" ? 0 : -1;
      t.addEventListener("click", function () { select(k, false); });
      t.addEventListener("keydown", function (e) {
        var n = items.length, j = null;
        if (e.key === "ArrowRight" || e.key === "ArrowDown") j = (k + 1) % n;
        else if (e.key === "ArrowLeft" || e.key === "ArrowUp") j = (k - 1 + n) % n;
        else if (e.key === "Home") j = 0;
        else if (e.key === "End") j = n - 1;
        if (j !== null) { e.preventDefault(); select(j, true); }
      });
    });
    return select;
  }

  /* Modes d'analyse */
  var modesList = $(".modes-list");
  if (modesList) {
    var panels = $$(".mpanel"), modeTabs = $$('[role="tab"]', modesList);
    tabs(modesList, function (i) {
      var id = modeTabs[i].getAttribute("aria-controls");
      panels.forEach(function (p) { p.hidden = p.id !== id; });
      if (modesList.scrollWidth > modesList.clientWidth) modesList.scrollTo({ left: modeTabs[i].offsetLeft - 20, behavior: reduce ? "auto" : "smooth" });
    });
  }

  function ouvrirMode() {
    var tab = /^#m-\d$/.test(location.hash) && document.getElementById(location.hash.slice(1));
    if (!tab) return;
    tab.click();
    document.getElementById("analyses").scrollIntoView();
  }
  window.addEventListener("hashchange", ouvrirMode);
  whenIntroDone(ouvrirMode);

  /* Le temps passé à chercher : la personne met ses propres chiffres, la page multiplie */
  var temps = $(".temps");
  if (temps) {
    var pas = $$(".pas", temps), total = $(".temps-t strong", temps);
    pas.forEach(function (g) {
      var valeurs = g.getAttribute("data-pas").split(" "), n = $("b", g), b = $$("button", g);
      function aller(d) {
        var i = Math.max(0, Math.min(valeurs.length - 1, valeurs.indexOf(n.textContent) + d));
        n.textContent = valeurs[i];
        b[0].disabled = !i; b[1].disabled = i === valeurs.length - 1;
        var min = pas.reduce(function (t, x) { return t * $("b", x).textContent; }, 21), h = Math.round(min / 60);
        total.textContent = min < 60 ? min + "\u00a0" + temps.getAttribute("data-minutes") : h + "\u00a0" + temps.getAttribute(h < 2 ? "data-heure" : "data-heures");
      }
      b[0].addEventListener("click", function () { aller(-1); });
      b[1].addEventListener("click", function () { aller(1); });
    });
  }

  /* Film de présentation : le lien ouvre le fichier ; avec un script, il se lit dans la page */
  var film = $("[data-film]"), salle = $(".film-d");
  if (film && salle && salle.showModal) {
    var ecran = $("video", salle);
    film.addEventListener("click", function (e) {
      e.preventDefault();
      if (!ecran.src) { ecran.poster = ecran.getAttribute("data-affiche"); ecran.src = film.getAttribute("href"); }
      salle.showModal();
      ecran.currentTime = 0;
      var lu = ecran.play();
      if (lu && lu.catch) lu.catch(function () { /* lecture refusée : les commandes restent */ });
    });
    salle.addEventListener("close", function () { ecran.pause(); });
    salle.addEventListener("click", function (e) { if (e.target === salle || e.target.closest(".film-x")) salle.close(); });
  }

  /* Contact */
  var mail = $("#mail-btn");
  if (mail && window.RAGORIA_CONTACT) mail.href = "mailto:" + window.RAGORIA_CONTACT + "?subject=" + encodeURIComponent(EN ? "Ragoria demo" : "Démonstration de Ragoria");
})();
