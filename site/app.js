/* Ragoria · interactions du site vitrine (sans bibliothèque).
   Le formulaire de téléchargement et de démonstration est géré par download.js. */
(function () {
  "use strict";

  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  var reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var body = document.body;
  var EN = document.documentElement.lang === "en";

  /* ——— Ouverture : une fois par session, passable, jamais bloquante ———
     Les documents plongent dans le O de RAGORIA, qui se remplit d'encre d'or ; l'encre coule en un trait
     sous le mot, puis ce même trait part souligner « page à l'appui » dans le titre. */
  var introReady = !body.classList.contains("intro-on");
  var introWaiters = [], lineReady = false, lineFlies = false;
  function whenIntroDone(fn) { if (introReady && !introWaiters.length) fn(); else introWaiters.push(fn); }
  function endIntro() {
    if (introReady) return;
    introReady = true;
    try { sessionStorage.setItem("ragoria.intro", "1"); } catch (e) { /* stockage indisponible */ }
    flyLine();
    flyWord();
    body.classList.add("intro-done");
    // Le titre attend que le mot ait dégagé le passage.
    setTimeout(function () { introWaiters.splice(0).forEach(function (fn) { fn(); }); }, 400);
  }
  /** Copie fixe d'un élément, qui voyage de son cadre d'origine jusqu'au cadre visé. */
  function travel(el, cls, from, to, lift, opts, done) {
    el.setAttribute("class", cls);
    el.style.cssText = "left:" + to.left + "px;top:" + to.top + "px;width:" + to.width + "px;height:" + to.height + "px";
    body.appendChild(el);
    var kx = from.width / to.width, ky = from.height / to.height, dx = from.left - to.left, dy = from.top - to.top;
    opts.fill = "both";
    el.animate([
      { transform: "translate(" + dx + "px," + dy + "px) scale(" + kx + "," + ky + ")" },
      { transform: "translate(" + dx * 0.5 + "px," + (dy * 0.5 - lift) + "px) scale(" + (1 + (kx - 1) * 0.45) + "," + (1 + (ky - 1) * 0.45) + ")", offset: 0.48 },
      { transform: "none" }
    ], opts).onfinish = function () { done(el); };
  }
  // Le mot vole jusqu'à sa place dans la barre du haut.
  function flyWord() {
    var land = function () { body.classList.add("logo-landed"); };
    var word = $(".intro-word"), target = $(".brand img");
    if (!word || !target || !word.animate) return land();
    var from = word.getBoundingClientRect(), to = target.getBoundingClientRect();
    if (!from.width || !to.width) return land();
    var fly = document.createElement("img");
    fly.src = target.currentSrc || target.src; fly.alt = "";
    word.style.visibility = "hidden";
    travel(fly, "intro-fly", from, to, 24, { duration: 820, easing: "cubic-bezier(.6,0,.2,1)" }, function (el) {
      land(); el.remove();
      target.animate([{ transform: "scale(1)" }, { transform: "scale(1.07)" }, { transform: "scale(1)" }], { duration: 280, easing: "ease-out" });
    });
  }
  // Le trait d'or vole jusque sous les mots soulignés du titre et y reste.
  function flyLine() {
    var line = $(".intro-line"), hand = $(".hero-title .hand"), mark = hand && $(".mark", hand);
    if (!lineReady || !line || !mark || !line.animate) return;
    var from = line.getBoundingClientRect(), r = mark.getBoundingClientRect(), w = hand.closest(".w");
    // Le titre attend un peu plus bas (il monte en apparaissant) : on vise sa place finale.
    var rise = w && window.DOMMatrixReadOnly ? new DOMMatrixReadOnly(getComputedStyle(w).transform).m42 : 0;
    var to = { left: r.left, top: r.top - rise, width: r.width, height: r.height };
    if (!to.width || to.top < 0 || to.top > window.innerHeight) return;
    lineFlies = true;
    var fly = line.cloneNode(true);
    line.style.visibility = "hidden";
    travel(fly, "intro-fly-line", from, to, -14, { duration: 1050, delay: 220, easing: "cubic-bezier(.6,0,.2,1)" }, function (el) {
      hand.classList.add("posed", "drawn");
      el.animate([{ opacity: 1 }, { opacity: 0 }], { duration: 160, fill: "forwards" }).onfinish = function () { el.remove(); };
    });
  }
  function playIntro() {
    var stage = $(".intro-stage"), sheets = $$(".intro-sheets li", stage), ink = $(".intro-ink"), o = $(".il-o");
    var draw = "cubic-bezier(.5,.05,.3,1)", spring = "cubic-bezier(.2,1.25,.4,1)";
    // 1. Le mot s'écrit, lettre après lettre.
    $$(".il", stage).forEach(function (g, i) {
      $$("path", g).forEach(function (p, j) {
        p.animate([{ strokeDashoffset: 1.1 }, { strokeDashoffset: 0 }], { duration: g === o ? 520 : 340, delay: 120 + i * 105 + j * 95, easing: draw, fill: "both" });
      });
    });
    // 2. Quatre documents se posent autour, chacun avec le logo de sa source.
    var w = stage.clientWidth, h = stage.clientHeight, tall = h > w * 0.8;
    var spots = tall ? [[-0.31, -0.35, -9], [0.3, -0.37, 8], [-0.27, 0.37, 7], [0.32, 0.35, -8]] : [[-0.4, -0.3, -10], [0.37, -0.34, 8], [-0.35, 0.34, 8], [0.41, 0.31, -9]];
    var box = $("svg.intro-word").getBoundingClientRect(), st = stage.getBoundingClientRect();
    var ox = box.left + box.width * 177 / 340 - st.left - w / 2, oy = box.top + box.height * 0.5 - st.top - h / 2;
    var T = function (x, y, a, s) { return "translate(" + x.toFixed(1) + "px," + y.toFixed(1) + "px) rotate(" + a + "deg) scale(" + s + ")"; };
    var dive = 1280, step = 165, fall = 500;
    sheets.forEach(function (li, i) {
      var x = spots[i][0] * w, y = spots[i][1] * h, a = spots[i][2];
      li.animate([{ transform: T(x * 1.35, y * 1.35, a * 2.4, 0.7), opacity: 0 }, { transform: T(x, y, a, 1), opacity: 1 }],
        { duration: 620, delay: 180 + i * 110, easing: spring, fill: "both" });
      // 3. Ils plongent l'un après l'autre dans le O, qui se remplit d'or.
      li.animate([
        { transform: T(x, y, a, 1), opacity: 1, easing: "cubic-bezier(.3,0,.6,.4)" },
        { transform: T(x * 1.05, y * 1.12, a * 1.5, 1.04), opacity: 1, offset: 0.22, easing: "cubic-bezier(.55,0,.7,.5)" },
        { transform: T(ox + (x - ox) * 0.2, oy + (y - oy) * 0.16, a * -1.2, 0.42), opacity: 1, offset: 0.82 },
        { transform: T(ox, oy, 0, 0.12), opacity: 0 }
      ], { duration: fall, delay: dive + i * step, fill: "forwards" });
      ink.animate([{ transform: "translateY(" + (62 - i * 15.5) + "px)" }, { transform: "translateY(" + (46.5 - i * 15.5) + "px)" }],
        { duration: 240, delay: dive + i * step + fall - 60, easing: "ease-out", fill: "forwards" });
      o.animate([{ transform: "scale(1)" }, { transform: "scale(1.13,1.07)" }, { transform: "scale(1)" }],
        { duration: 220, delay: dive + i * step + fall - 60, easing: "ease-out" });
    });
    // 4. Une goutte tombe du O et s'étale en un trait sous le mot.
    var pour = dive + 3 * step + fall + 200, line = $(".intro-line");
    ink.animate([{ transform: "translateY(0)" }, { transform: "translateY(62px)" }], { duration: 460, delay: pour, easing: "cubic-bezier(.5,0,.6,1)", fill: "forwards" });
    $(".intro-drop").animate([{ transform: "translateY(-6px) scale(.5)", opacity: 0 }, { transform: "translateY(0) scale(1)", opacity: 1, offset: 0.4 }, { transform: "translateY(13px) scale(1.25,.8)", opacity: 1, offset: 0.95 }, { transform: "translateY(13px) scale(1.4,.4)", opacity: 0 }],
      { duration: 260, delay: pour - 20, easing: "ease-in", fill: "forwards" });
    line.animate([{ clipPath: "inset(-60% 46% -60% 54%)" }, { clipPath: "inset(-60% -3% -60% -3%)" }], { duration: 560, delay: pour + 190, easing: "cubic-bezier(.2,.75,.25,1)", fill: "forwards" })
      .onfinish = function () { lineReady = true; };
    return pour + 1000;
  }
  if (!introReady) {
    var intro = $(".intro");
    if (!intro || !intro.animate) endIntro();
    else {
      setTimeout(endIntro, playIntro());
      intro.addEventListener("click", endIntro);
      document.addEventListener("keydown", function (e) { if (e.key === "Escape") endIntro(); }, { once: true });
    }
  }

  /* ——— Scènes animées : chaque trait se dessine à son tour, puis la scène vit tant qu'elle est visible ——— */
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

  /* ——— Navigation ——— */
  var nav = $("#nav");
  function onScroll() { nav.classList.toggle("scrolled", window.scrollY > 8); }
  window.addEventListener("scroll", onScroll, { passive: true });
  onScroll();

  var burger = $(".burger"), menu = $("#menu-mobile");
  function setMenu(open) {
    burger.setAttribute("aria-expanded", String(open));
    burger.setAttribute("aria-label", open ? (EN ? "Close menu" : "Fermer le menu") : (EN ? "Open menu" : "Ouvrir le menu"));
    menu.hidden = !open;
  }
  burger.addEventListener("click", function () { setMenu(menu.hidden); });
  $$("a", menu).forEach(function (a) { a.addEventListener("click", function () { setMenu(false); }); });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape" && !menu.hidden) { setMenu(false); burger.focus(); } });
  window.addEventListener("resize", function () { if (window.innerWidth > 1060 && !menu.hidden) setMenu(false); });

  var links = $$(".nav-links a");
  if ("IntersectionObserver" in window) {
    var byId = {};
    links.forEach(function (a) { byId[a.getAttribute("href").slice(1)] = a; });
    var spy = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) {
        if (!e.isIntersecting) return;
        links.forEach(function (a) { a.classList.remove("active"); a.removeAttribute("aria-current"); });
        var a = byId[e.target.id];
        if (a) { a.classList.add("active"); a.setAttribute("aria-current", "true"); }
      });
    }, { rootMargin: "-45% 0px -50% 0px" });
    Object.keys(byId).forEach(function (id) { var s = document.getElementById(id); if (s) spy.observe(s); });
  }

  /* ——— Menus en colonnes (Produit, Développeurs) ———
     Ordinateur : s'ouvrent au clic ou au survol, sous la barre du haut ; un seul à la fois.
     Téléphone et tablette : chaque bloc est déplacé dans le menu et s'ouvre comme un accordéon. */
  var megas = $$(".mega");
  if (megas.length) {
    var navEl = $("#nav"), small = window.matchMedia("(max-width: 1060px)");
    var hoverable = window.matchMedia("(hover: hover) and (pointer: fine)");
    var allMegas = [];
    megas.forEach(function (mega) {
      var id = mega.id;
      var deskBtn = $('.nav-drop[aria-controls="' + id + '"]'), mBtn = $('.mm-drop[aria-controls="' + id + '"]');
      if (!deskBtn) return;
      var dropBtns = [deskBtn, mBtn].filter(Boolean), slot = mBtn ? mBtn.nextElementSibling : null;
      var timer = null, openedAt = 0, hush = false;
      function align() {
        // Le menu étroit se place sous son bouton, sans sortir de l'écran.
        if (!mega.classList.contains("mega-2")) return;
        if (small.matches) { mega.style.left = ""; return; }
        var nr = navEl.getBoundingClientRect(), br = deskBtn.getBoundingClientRect(), w = mega.offsetWidth;
        var x = br.left + br.width / 2 - nr.left;
        x = Math.max(w / 2 + 24, Math.min(nr.width - w / 2 - 24, x));
        mega.style.left = x + "px";
      }
      function setMega(open) {
        if (open) allMegas.forEach(function (o) { if (o.mega !== mega) o.set(false); });
        if (open && !mega.classList.contains("open")) { openedAt = Date.now(); align(); }
        mega.classList.toggle("open", open);
        dropBtns.forEach(function (b) { b.setAttribute("aria-expanded", String(open)); });
      }
      allMegas.push({ mega: mega, set: setMega });
      function place() {
        setMega(false);
        if (small.matches && slot) { if (mega.parentNode !== slot) slot.appendChild(mega); }
        else if (mega.parentNode !== navEl) navEl.appendChild(mega);
        align();
      }
      place();
      if (small.addEventListener) small.addEventListener("change", place); else small.addListener(place);
      window.addEventListener("resize", align);
      dropBtns.forEach(function (b) {
        b.addEventListener("click", function () {
          clearTimeout(timer);
          var isOpen = mega.classList.contains("open");
          // Ouvert par le survol à l'instant : le clic qui suit ne doit pas le refermer.
          if (isOpen && Date.now() - openedAt < 500 && !small.matches) return;
          setMega(!isOpen);
        });
      });
      function later(open, ms) { clearTimeout(timer); timer = setTimeout(function () { setMega(open); }, ms); }
      [deskBtn, mega].forEach(function (el) {
        el.addEventListener("mouseenter", function () { if (hoverable.matches && !small.matches && !hush) later(true, 90); });
        el.addEventListener("mouseleave", function () { hush = false; if (hoverable.matches && !small.matches) later(false, 220); });
      });
      document.addEventListener("click", function (e) {
        if (small.matches || !mega.classList.contains("open")) return;
        if (!mega.contains(e.target) && !deskBtn.contains(e.target)) setMega(false);
      });
      document.addEventListener("keydown", function (e) {
        if (e.key === "Escape" && mega.classList.contains("open") && !small.matches) { setMega(false); deskBtn.focus(); }
      });
      mega.addEventListener("focusout", function (e) {
        if (small.matches) return;
        var to = e.relatedTarget;
        if (to && !mega.contains(to) && to !== deskBtn) setMega(false);
      });
      $$("a", mega).forEach(function (a) {
        a.addEventListener("click", function () {
          var m = a.getAttribute("data-mode"), tab = m !== null && document.getElementById("m-" + m);
          if (tab) tab.click();
          // Après un choix, le menu reste fermé tant que la souris n'en est pas sortie.
          clearTimeout(timer); hush = true;
          setMega(false);
          if (small.matches && typeof setMenu === "function") setMenu(false);
        });
      });
      // Le bouton Produit se souligne quand on lit une des parties qu'il regroupe.
      if (id === "mega-produit" && "IntersectionObserver" in window) {
        var group = ["produit", "application", "analyses", "fonctionnement", "droits"], seen = {};
        var gspy = new IntersectionObserver(function (entries) {
          entries.forEach(function (e) { seen[e.target.id] = e.isIntersecting; });
          var on = group.some(function (gid) { return seen[gid]; });
          deskBtn.classList.toggle("active", on);
          if (on) $$(".nav-links a").forEach(function (a) { a.classList.remove("active"); a.removeAttribute("aria-current"); });
        }, { rootMargin: "-45% 0px -50% 0px" });
        group.forEach(function (gid) { var sec = document.getElementById(gid); if (sec) gspy.observe(sec); });
      }
    });
  }

  /* ——— Apparition douce des blocs ——— */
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

  /* ——— Traits dessinés à la main ——— */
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
      if (heroHand && !lineFlies) draw(heroHand, 900);
      heroDoodles.forEach(function (d, i) { draw(d, d.classList.contains("hero-arrow") ? 1700 : 700 + i * 350); });
    });
    var others = $$(".hand, .doodle").filter(function (el) { return el !== heroHand && heroDoodles.indexOf(el) < 0; });
    if ("IntersectionObserver" in window) {
      var dro = new IntersectionObserver(function (entries) {
        entries.forEach(function (e) {
          if (!e.isIntersecting) return;
          var el = e.target, li = el.closest(".flow li");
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

  /* ——— Onglets accessibles (flèches, Début, Fin) ——— */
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

  /* ——— Modes d'analyse ——— */
  var modesList = $(".modes-list");
  if (modesList) {
    var panels = $$(".mpanel");
    tabs(modesList, function (i) { panels.forEach(function (p, k) { p.hidden = k !== i; }); });
  }

  /* ——— Démonstration : documents fictifs, mêmes règles que le produit ——— */
  var SCENARIOS_EN = [
    {
      conv: "Original land titles",
      q: "Where are the original land titles kept?",
      found: 3,
      a: { type: "p", text: "According to the filing plan, the original land titles are kept in the **ground-floor archive room, strongbox no. 2**[1]. They never leave the room: they are consulted on site, on written request to the archives department[1]." },
      src: [{
        file: "plan_de_classement.pdf", page: 5, pages: 12, date: "Version of 6 January 2026",
        quote: "Series F – Property. The original land titles are kept in the ground-floor archive room, strongbox no. 2.",
        doc: [
          ["h5", "Series E – Contracts"],
          ["p", "Signed contracts are filed by year, then by counterparty, on shelves R3 to R6 of the archive room."],
          ["h5", "Series F – Property"],
          ["p", "**The original land titles are kept in the ground-floor archive room, strongbox no. 2.** Only certified copies circulate in the departments."],
          ["p", "**They never leave the room: they are consulted on site, on written request to the archives department**, which keeps the consultation register."]
        ]
      }]
    },
    {
      conv: "Laptop quotes",
      q: "Compare the two quotes for the laptops.",
      found: 7,
      a: { type: "table", text: "The first quote is cheaper. The second delivers faster and has a longer warranty.",
        rows: [["Criterion", "Kora Informatique", "Lagune Bureautique"], ["Total price (12 units)", "6,840,000 FCFA[1]", "7,260,000 FCFA[2]"], ["Delivery", "3 weeks[1]", "10 days[2]"], ["Warranty", "1 year[1]", "2 years[2]"]] },
      src: [{
        file: "devis_kora_informatique.pdf", page: 1, pages: 2, date: "Received 18 November 2025",
        quote: "12 laptops at 570,000 FCFA each, i.e. 6,840,000 FCFA including tax. Delivery within three weeks. One-year manufacturer warranty.",
        doc: [
          ["h4", "Quote no. KI-2025-118"],
          ["p", "Subject: supply of twelve (12) laptops for the administrative department."],
          ["p", "**Unit price: 570,000 FCFA. Total: 6,840,000 FCFA including tax.**"],
          ["p", "**Delivery within three (3) weeks** of receipt of the purchase order. **One (1) year manufacturer warranty**, parts and labour."]
        ]
      }, {
        file: "devis_lagune_bureautique.pdf", page: 2, pages: 3, date: "Received 21 November 2025",
        quote: "Total amount: 7,260,000 FCFA including tax for 12 units. Delivery within 10 working days. Two-year on-site warranty.",
        doc: [
          ["h4", "Commercial proposal · IT equipment"],
          ["p", "**Total amount: 7,260,000 FCFA including tax for twelve (12) units**, bags and installation included."],
          ["h5", "Terms"],
          ["p", "**Delivery within ten (10) working days. Two (2) year on-site warranty**, with a replacement unit during repairs."]
        ]
      }]
    },
    {
      conv: "Timeline of file 2041",
      q: "Trace the timeline of loan file no. 2041.",
      found: 6,
      a: { type: "tl", text: "Here is the file’s timeline, based on the three documents that mention it.",
        items: [["12 Jan", "Loan application filed[1]"], ["3 Feb", "Credit committee approval[2]"], ["10 Feb", "Agreement signed[3]"], ["1 Mar", "First disbursement[3]"]] },
      src: [{
        file: "demande_credit_2041.pdf", page: 1, pages: 3, date: "Received 12 January 2026",
        quote: "Financing application filed on 12 January 2026 by Établissements Koffi & Fils, for an amount of 25,000,000 FCFA.",
        doc: [
          ["h4", "Financing application no. 2041"],
          ["p", "**Application filed on 12 January 2026** at the main branch by Établissements Koffi & Fils, represented by their manager."],
          ["p", "Purpose: purchase of printing equipment. Amount requested: 25,000,000 FCFA, over 36 months."],
          ["p", "Attachments: articles of association, financial statements for the last two years, supplier quote."]
        ]
      }, {
        file: "pv_comite_credit.docx", page: 3, pages: 5, date: "Meeting of 3 February 2026",
        quote: "File no. 2041: after review, the committee gives a favourable opinion, subject to a guarantee on the financed equipment.",
        doc: [
          ["h4", "Minutes of the credit committee"],
          ["p", "Present: the head of lending, the risk manager, two credit analysts."],
          ["h5", "Item 4 – File no. 2041"],
          ["p", "After review, **the committee gives a favourable opinion on 3 February 2026**, subject to a guarantee on the financed equipment."]
        ]
      }, {
        file: "convention_2041.pdf", page: 6, pages: 6, date: "Signed 10 February 2026",
        quote: "Done in two copies, on 10 February 2026. The first disbursement will take place on 1 March 2026, on presentation of the supplier’s invoice.",
        doc: [
          ["h5", "Article 11 – Release of funds"],
          ["p", "**The first disbursement will take place on 1 March 2026**, on presentation of the supplier’s final invoice."],
          ["h5", "Article 12 – Signatures"],
          ["p", "**Done in two original copies, on 10 February 2026**, each party acknowledging receipt of one."]
        ]
      }]
    },
    {
      conv: "Management pay",
      q: "What is the managing director’s salary?",
      found: 0,
      a: { type: "refuse", text: "The documents you have access to don’t allow this question to be answered." },
      src: []
    }
  ];
  var SCENARIOS = [
    {
      conv: "Originaux des titres fonciers",
      q: "Où sont conservés les originaux des titres fonciers ?",
      found: 3,
      a: { type: "p", text: "D’après le plan de classement, les originaux des titres fonciers sont conservés au **local d’archives du rez-de-chaussée, armoire forte n° 2**[1]. Ils ne sortent pas du local : on les consulte sur place, sur demande écrite au service des archives[1]." },
      src: [{
        file: "plan_de_classement.pdf", page: 5, pages: 12, date: "Version du 6 janvier 2026",
        quote: "Série F – Patrimoine. Les originaux des titres fonciers sont conservés au local d’archives du rez-de-chaussée, armoire forte n° 2.",
        doc: [
          ["h5", "Série E – Contrats"],
          ["p", "Les contrats signés sont classés par année puis par cocontractant, dans les rayonnages R3 à R6 du local d’archives."],
          ["h5", "Série F – Patrimoine"],
          ["p", "**Les originaux des titres fonciers sont conservés au local d’archives du rez-de-chaussée, armoire forte n° 2.** Seules des copies certifiées circulent dans les services."],
          ["p", "**Ils ne quittent pas le local : la consultation se fait sur place, sur demande écrite adressée au service des archives**, qui tient le registre des consultations."]
        ]
      }]
    },
    {
      conv: "Devis des ordinateurs portables",
      q: "Compare les deux devis pour les ordinateurs portables.",
      found: 7,
      a: { type: "table", text: "Le premier devis est moins cher. Le second livre plus vite et garantit plus longtemps.",
        rows: [["Critère", "Kora Informatique", "Lagune Bureautique"], ["Prix total (12 postes)", "6 840 000 FCFA[1]", "7 260 000 FCFA[2]"], ["Livraison", "3 semaines[1]", "10 jours[2]"], ["Garantie", "1 an[1]", "2 ans[2]"]] },
      src: [{
        file: "devis_kora_informatique.pdf", page: 1, pages: 2, date: "Reçu le 18 novembre 2025",
        quote: "12 ordinateurs portables, 570 000 FCFA l’unité, soit 6 840 000 FCFA TTC. Livraison sous trois semaines. Garantie constructeur d’un an.",
        doc: [
          ["h4", "Devis n° KI-2025-118"],
          ["p", "Objet : fourniture de douze (12) ordinateurs portables pour le service administratif."],
          ["p", "**Prix unitaire : 570 000 FCFA. Total : 6 840 000 FCFA TTC.**"],
          ["p", "**Livraison sous trois (3) semaines** après réception du bon de commande. **Garantie constructeur d’un (1) an**, pièces et main-d'œuvre."]
        ]
      }, {
        file: "devis_lagune_bureautique.pdf", page: 2, pages: 3, date: "Reçu le 21 novembre 2025",
        quote: "Montant total : 7 260 000 FCFA TTC pour 12 postes. Livraison sous 10 jours ouvrés. Garantie de deux ans sur site.",
        doc: [
          ["h4", "Proposition commerciale · équipement informatique"],
          ["p", "**Montant total : 7 260 000 FCFA TTC pour douze (12) postes**, sacoches et installation comprises."],
          ["h5", "Conditions"],
          ["p", "**Livraison sous dix (10) jours ouvrés. Garantie de deux (2) ans sur site**, avec un poste de remplacement pendant les réparations."]
        ]
      }]
    },
    {
      conv: "Chronologie du dossier 2041",
      q: "Retrace la chronologie du dossier de crédit n° 2041.",
      found: 6,
      a: { type: "tl", text: "Voici la chronologie du dossier, d’après les trois pièces qui le mentionnent.",
        items: [["12 janv.", "Dépôt de la demande de crédit[1]"], ["3 févr.", "Avis favorable du comité de crédit[2]"], ["10 févr.", "Signature de la convention[3]"], ["1er mars", "Premier décaissement[3]"]] },
      src: [{
        file: "demande_credit_2041.pdf", page: 1, pages: 3, date: "Reçue le 12 janvier 2026",
        quote: "Demande de financement déposée le 12 janvier 2026 par les Établissements Koffi & Fils, pour un montant de 25 000 000 FCFA.",
        doc: [
          ["h4", "Demande de financement n° 2041"],
          ["p", "**Demande déposée le 12 janvier 2026** à l’agence principale par les Établissements Koffi & Fils, représentés par leur gérant."],
          ["p", "Objet : acquisition de matériel d’impression. Montant sollicité : 25 000 000 FCFA, sur une durée de 36 mois."],
          ["p", "Pièces jointes : statuts, états financiers des deux derniers exercices, devis du fournisseur."]
        ]
      }, {
        file: "pv_comite_credit.docx", page: 3, pages: 5, date: "Séance du 3 février 2026",
        quote: "Dossier n° 2041 : après examen, le comité émet un avis favorable, sous réserve de la constitution d’une garantie sur le matériel financé.",
        doc: [
          ["h4", "Procès-verbal du comité de crédit"],
          ["p", "Présents : la directrice des engagements, le responsable des risques, deux analystes crédit."],
          ["h5", "Point 4 – Dossier n° 2041"],
          ["p", "Après examen, **le comité émet un avis favorable le 3 février 2026**, sous réserve de la constitution d’une garantie sur le matériel financé."]
        ]
      }, {
        file: "convention_2041.pdf", page: 6, pages: 6, date: "Signée le 10 février 2026",
        quote: "Fait en deux exemplaires, le 10 février 2026. Le premier décaissement interviendra le 1er mars 2026, sur présentation de la facture du fournisseur.",
        doc: [
          ["h5", "Article 11 – Mise à disposition des fonds"],
          ["p", "**Le premier décaissement interviendra le 1er mars 2026**, sur présentation de la facture définitive du fournisseur."],
          ["h5", "Article 12 – Signatures"],
          ["p", "**Fait en deux exemplaires originaux, le 10 février 2026**, chaque partie reconnaissant en avoir reçu un."]
        ]
      }]
    },
    {
      conv: "Rémunération de la direction",
      q: "Quel est le salaire du directeur général ?",
      found: 0,
      a: { type: "refuse", text: "Les documents auxquels vous avez accès ne permettent pas de répondre à cette question." },
      src: []
    }
  ];
  if (EN) SCENARIOS = SCENARIOS_EN;

  var app = $("#demo");
  if (!app) return;
  var qEl = $("#c-q"), textEl = $("#c-text"), foundEl = $("#c-found"), countEl = $("#c-count");
  var groundedEl = $("#c-grounded"), chipsEl = $("#c-chips"), tabsEl = $("#c-doctabs"), viewEl = $("#c-docview");
  var answerEl = $(".answer", app), stepsEls = $$("#c-steps li"), convEl = $("#side-current");
  var scTabs = $$(".scenarios [role=tab]");
  var timers = [], nextTimer = null, auto = !reduce, current = 0, visible = false, started = false;

  var pop = document.createElement("div");
  pop.className = "cite-pop";
  pop.setAttribute("role", "tooltip");
  pop.id = "cite-pop";
  app.appendChild(pop);

  function esc(s) { return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;"); }
  function md(s) {
    return esc(s)
      .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
      .replace(/\[(\d)\]/g, function (_, n) { return '<button type="button" class="cite" data-src="' + (n - 1) + '" aria-label="Source ' + n + '">' + n + "</button>"; });
  }
  function plain(s) { return s.replace(/\*\*|\[\d\]/g, ""); }
  function later(fn, ms) { timers.push(setTimeout(fn, ms)); }
  function clear() { timers.forEach(clearTimeout); timers = []; }
  function plural(n, one, many) { return n + " " + (n > 1 ? many : one); }

  function renderAnswer(sc) {
    var a = sc.a, html = "";
    if (a.type === "p") html = "<p>" + md(a.text) + "</p>";
    else if (a.type === "refuse") html = '<div class="refusal"><svg class="i" aria-hidden="true"><use href="#i-lock"/></svg><p>' + md(a.text) + "</p></div>";
    else if (a.type === "tl") html = "<p>" + md(a.text) + '</p><ol class="tl">' + a.items.map(function (r) { return "<li><time>" + esc(r[0]) + "</time><span>" + md(r[1]) + "</span></li>"; }).join("") + "</ol>";
    else if (a.type === "table") {
      var h = a.rows[0], r = a.rows.slice(1);
      html = "<p>" + md(a.text) + "</p><table><thead><tr>" + h.map(function (x) { return '<th scope="col">' + md(x) + "</th>"; }).join("") + "</tr></thead><tbody>" +
        r.map(function (row) { return "<tr>" + row.map(function (x, k) { return k ? "<td>" + md(x) + "</td>" : '<th scope="row">' + md(x) + "</th>"; }).join("") + "</tr>"; }).join("") + "</tbody></table>";
    }
    textEl.innerHTML = html;
  }

  function renderMeta(sc) {
    var n = sc.src.length, files = [];
    sc.src.forEach(function (s) { if (files.indexOf(s.file) < 0) files.push(s.file); });
    groundedEl.parentNode.classList.toggle("none", !n);
    groundedEl.textContent = n ? (EN ? "Grounded in " : "Ancrée dans ") + plural(files.length, "document", "documents") : (EN ? "No readable passage" : "Aucun passage consultable");
    chipsEl.innerHTML = files.map(function (f) { return '<span class="doc-chip"><svg class="i" aria-hidden="true"><use href="#i-file"/></svg>' + esc(f) + "</span>"; }).join("");
    countEl.textContent = n ? plural(n, "source", "sources") : (EN ? "No source" : "Aucune source");
  }

  function renderDocTabs(sc) {
    tabsEl.innerHTML = sc.src.map(function (s, i) {
      return '<button type="button" class="doc-tab" role="tab" aria-selected="false" data-src="' + i + '"><b>' + (i + 1) + "</b><span>" + esc(s.file) + "</span></button>";
    }).join("");
    if (!sc.src.length) {
      viewEl.innerHTML = '<div class="doc-empty"><div><svg class="i" aria-hidden="true"><use href="#i-lock"/></svg>' + (EN ? "None of the documents you can read covers this question.<br>Documents closed to you are never used to answer you." : "Aucun document que vous pouvez lire ne traite de cette question.<br>Les documents qui vous sont fermés ne sont jamais utilisés pour vous répondre.") + '</div></div>';
    } else {
      viewEl.innerHTML = '<div class="doc-empty"><div><svg class="i" aria-hidden="true"><use href="#i-file"/></svg>' + (EN ? "Sources appear here." : "Les sources s'affichent ici.") + '</div></div>';
    }
  }

  function showDoc(i, scroll) {
    var sc = SCENARIOS[current], s = sc.src[i];
    if (!s) return;
    $$(".doc-tab", tabsEl).forEach(function (t, k) { t.setAttribute("aria-selected", String(k === i)); });
    $$("button.cite", textEl).forEach(function (c) { c.classList.toggle("on", +c.dataset.src === i); });
    var html = s.doc.map(function (b) {
      var inner = esc(b[1]).replace(/\*\*([^*]+)\*\*/g, "<mark>$1</mark>");
      return b[0] === "h4" ? "<h4>" + inner + "</h4>" : b[0] === "h5" ? "<h5>" + inner + "</h5>" : "<p>" + inner + "</p>";
    }).join("");
    viewEl.innerHTML = '<article class="doc-page" aria-label="' + esc(s.file) + ", page " + s.page + '"><header><span>' + esc(s.file) + "</span><span>Page " + s.page + (EN ? " of " : " sur ") + s.pages + "</span></header>" + html +
      "<footer>— " + s.page + " —</footer></article>" +
      '<div class="doc-meta"><span><svg class="i" aria-hidden="true"><use href="#i-clock"/></svg>' + esc(s.date) + '</span><span><svg class="i" aria-hidden="true"><use href="#i-lock"/></svg>' + (EN ? "You have access" : "Vous avez accès") + '</span></div>';
    var mark = $("mark", viewEl);
    if (mark && scroll !== false) {
      var top = mark.offsetTop - viewEl.clientHeight * 0.3;
      viewEl.scrollTo({ top: Math.max(0, top), behavior: reduce ? "auto" : "smooth" });
    } else viewEl.scrollTop = 0;
  }

  function showPop(btn) {
    var s = SCENARIOS[current].src[+btn.dataset.src];
    if (!s) return;
    pop.innerHTML = "<strong>" + esc(s.file) + " · page " + s.page + "</strong>" + (EN ? "“" + esc(s.quote) + "”" : "« " + esc(s.quote) + " »");
    var a = app.getBoundingClientRect(), b = btn.getBoundingClientRect();
    var w = Math.min(300, a.width - 24);
    var left = Math.min(Math.max(12, b.left - a.left - w / 2 + b.width / 2), a.width - w - 12);
    pop.style.width = w + "px";
    pop.style.left = left + "px";
    pop.style.top = (b.bottom - a.top + 8) + "px";
    btn.setAttribute("aria-describedby", "cite-pop");
    pop.classList.add("show");
  }
  function hidePop() { pop.classList.remove("show"); }

  textEl.addEventListener("mouseover", function (e) { var c = e.target.closest("button.cite"); if (c) showPop(c); });
  textEl.addEventListener("mouseout", function (e) { if (e.target.closest("button.cite")) hidePop(); });
  textEl.addEventListener("focusin", function (e) { var c = e.target.closest("button.cite"); if (c) showPop(c); });
  textEl.addEventListener("focusout", hidePop);
  textEl.addEventListener("click", function (e) {
    var c = e.target.closest("button.cite");
    if (!c) return;
    stopAuto();
    showDoc(+c.dataset.src);
    showPop(c);
  });
  tabsEl.addEventListener("click", function (e) {
    var t = e.target.closest(".doc-tab");
    if (!t) return;
    stopAuto();
    showDoc(+t.dataset.src);
  });
  app.addEventListener("mouseleave", hidePop);

  // Toute interaction avec l'exemple arrête l'enchaînement automatique (WCAG 2.2.2).
  function stopAuto() { auto = false; clearTimeout(nextTimer); }
  app.addEventListener("pointerenter", function (e) { if (e.pointerType === "mouse") stopAuto(); });
  app.addEventListener("focusin", stopAuto);

  function setSteps(state) {
    // state : tableau de "", "run" ou "on" pour chacune des trois étapes
    stepsEls.forEach(function (li, k) { li.classList.remove("on", "run"); if (state[k]) li.classList.add(state[k]); });
  }

  function finish(sc) {
    renderAnswer(sc);
    renderMeta(sc);
    textEl.removeAttribute("aria-busy");
    answerEl.classList.remove("writing");
    setSteps(["on", "on", "on"]);
    if (sc.src.length) later(function () { showDoc(0); }, reduce ? 0 : 350);
    // Un seul tour des quatre exemples, puis l'exemple reste immobile.
    if (auto && current < SCENARIOS.length - 1) nextTimer = setTimeout(function () { if (visible && auto) play(current + 1); }, 7000 + sc.src.length * 900);
  }

  function play(i) {
    clear(); clearTimeout(nextTimer); hidePop();
    current = i; started = true;
    var sc = SCENARIOS[i];
    scTabs.forEach(function (t, k) { t.setAttribute("aria-selected", String(k === i)); t.tabIndex = k === i ? 0 : -1; });
    var row = scTabs[i].parentNode;
    if (row.scrollWidth > row.clientWidth) {
      var dx = scTabs[i].getBoundingClientRect().left - row.getBoundingClientRect().left - 20;
      row.scrollTo({ left: row.scrollLeft + dx, behavior: reduce ? "auto" : "smooth" });
    }
    qEl.textContent = sc.q;
    convEl.textContent = sc.conv;
    foundEl.textContent = sc.found ? sc.found + (EN ? " passages selected" : " passages retenus") : (EN ? "No readable passage" : "Aucun passage consultable");
    renderDocTabs(sc);
    renderMeta(sc);
    if (reduce) { finish(sc); return; }

    answerEl.classList.add("writing");
    textEl.setAttribute("aria-busy", "true");
    textEl.innerHTML = '<p><span class="caret"></span></p>';
    foundEl.textContent = EN ? "Relevant passages" : "Passages pertinents";
    setSteps(["run", "", ""]);
    later(function () {
      setSteps(["on", "run", ""]);
    }, 650);
    later(function () {
      foundEl.textContent = sc.found ? sc.found + (EN ? " passages selected" : " passages retenus") : (EN ? "No readable passage" : "Aucun passage consultable");
      setSteps(["on", "on", "run"]);
      var full = plain(sc.a.text), n = 0;
      (function type() {
        n += 2 + Math.round(Math.random() * 2);
        textEl.innerHTML = "<p>" + esc(full.slice(0, n)) + '<span class="caret"></span></p>';
        if (n < full.length) later(type, 24);
        else later(function () { finish(sc); }, 220);
      })();
    }, 1350);
  }

  tabs($(".scenarios"), function (i) { stopAuto(); play(i); });

  // L'exemple ne s'anime que lorsqu'il est visible, et après l'introduction.
  function startIfVisible() { if (visible && !started) play(0); }
  if ("IntersectionObserver" in window) {
    new IntersectionObserver(function (entries) {
      entries.forEach(function (e) {
        visible = e.isIntersecting;
        if (!visible) clearTimeout(nextTimer);
        else whenIntroDone(function () {
          if (!started) startIfVisible();
          else if (auto && current < SCENARIOS.length - 1 && !answerEl.classList.contains("writing")) nextTimer = setTimeout(function () { if (visible && auto) play(current + 1); }, 2500);
        });
      });
    }, { threshold: 0.25 }).observe(app);
  } else {
    visible = true; whenIntroDone(startIfVisible);
  }

  // État initial sans animation : la première source est déjà ouverte.
  renderDocTabs(SCENARIOS[0]);
  showDoc(0, false);

  /* ——— Contact ——— */
  var mail = $("#mail-btn");
  if (mail && window.RAGORIA_CONTACT) mail.href = "mailto:" + window.RAGORIA_CONTACT + "?subject=" + encodeURIComponent(EN ? "Ragoria demo" : "Démonstration de Ragoria");
})();
