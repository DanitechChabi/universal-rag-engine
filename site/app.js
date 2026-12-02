/* Ragoria — interactions du site vitrine (sans bibliothèque). */
(function () {
  "use strict";
  var reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };

  // — Intro : courte, une seule fois par visite —
  var seen = false;
  try { seen = sessionStorage.getItem("ragoria.intro") === "1"; sessionStorage.setItem("ragoria.intro", "1"); } catch (e) { /* stockage indisponible */ }
  // L'ouverture animée du logo (≈ 4 s) se joue en entier à la première visite ; « Passer » l'abrège.
  var opened = false;
  function open() { if (opened) return; opened = true; document.body.classList.remove("loading"); start(); }
  setTimeout(open, reduce || seen ? 0 : 3900);
  var skip = document.querySelector(".intro-skip");
  if (skip) skip.addEventListener("click", open);

  // — Vidéos : jamais avant l'affichage de la page ; versions légères sur téléphone ;
  //   aucune vidéo en mode « économie de données » ou sur connexion lente (l'affiche reste). —
  var small = window.matchMedia("(max-width: 760px)").matches;
  var conn = navigator.connection || {};
  var lite = !!conn.saveData || /(^|-)(2g|3g)$/.test(conn.effectiveType || "");
  function whenIdle(fn) {
    function go() { (window.requestIdleCallback || function (f) { setTimeout(f, 1); })(function () { setTimeout(fn, small ? 1200 : 300); }); }
    if (document.readyState === "complete") go(); else addEventListener("load", go);
  }
  function pick(full, mobile) { return small && mobile ? mobile : full; }
  function visibility(el, onIn, onOut, margin) {
    if (!("IntersectionObserver" in window)) { onIn(); return; }
    new IntersectionObserver(function (es) { es.forEach(function (e) { (e.isIntersecting ? onIn : onOut)(); }); }, { rootMargin: margin || "0px" }).observe(el);
  }

  (function reel() {
    var host = document.querySelector(".hero-reel");
    if (!host || reduce || lite) return;
    var clips = host.getAttribute("data-clips").split(",").map(function (c) {
      var p = c.split("|"); return { src: pick(p[0], p[2]), poster: pick(p[1], p[3]) };
    });
    whenIdle(function () {
      var videos = clips.map(function (c) {
        var v = document.createElement("video");
        v.className = "hero-video"; v.muted = true; v.playsInline = true; v.preload = "none"; v.poster = c.poster;
        v.setAttribute("muted", ""); v.setAttribute("playsinline", "");
        host.appendChild(v);
        return v;
      });
      var current = 0, visible = true;
      function load(i) { if (!videos[i].getAttribute("src")) { videos[i].src = clips[i].src; videos[i].preload = "auto"; } }
      function play(i) {
        var v = videos[i];
        load(i); v.currentTime = 0;
        var pr = v.play(); if (pr && pr.catch) pr.catch(function () {});
      }
      videos.forEach(function (v, i) {
        // Fondu seulement quand l'image bouge vraiment : jamais d'écran noir pendant le chargement.
        v.addEventListener("playing", function () {
          videos.forEach(function (o, j) { o.classList.toggle("on", j === i); });
          if (videos.length > 1) setTimeout(function () { load((i + 1) % videos.length); }, 2500);
        });
        v.addEventListener("ended", function () { current = (i + 1) % videos.length; if (visible) play(current); });
      });
      if (videos.length === 1) videos[0].loop = true;
      play(0);
      visibility(host, function () { visible = true; var pr = videos[current].play(); if (pr && pr.catch) pr.catch(function () {}); },
        function () { visible = false; videos[current].pause(); });
    });
  })();

  // Vidéo de l'appel final : chargée à l'approche, mise en pause hors de l'écran.
  $$("video.lazy-video").forEach(function (v) {
    var poster = pick(v.getAttribute("data-poster"), v.getAttribute("data-poster-m"));
    if (reduce || lite) { v.poster = poster; return; }
    visibility(v, function () {
      if (!v.getAttribute("src")) { v.poster = poster; v.src = pick(v.getAttribute("data-src"), v.getAttribute("data-src-m")); v.preload = "auto"; }
      var pr = v.play(); if (pr && pr.catch) pr.catch(function () {});
    }, function () { if (v.getAttribute("src")) v.pause(); }, "300px");
  });

  // — Navigation : fond au défilement, progression, lien actif, menu mobile —
  var nav = $("#nav"), progress = $(".progress");
  function onScroll() {
    var h = document.documentElement;
    nav.classList.toggle("scrolled", h.scrollTop > 30);
    progress.style.setProperty("--p", (h.scrollTop / Math.max(1, h.scrollHeight - h.clientHeight)).toFixed(4));
    parallax();
  }
  addEventListener("scroll", onScroll, { passive: true });
  var links = $$(".nav-links a");
  var sectionObs = new IntersectionObserver(function (entries) {
    entries.forEach(function (e) {
      if (!e.isIntersecting) return;
      links.forEach(function (a) { a.classList.toggle("active", a.getAttribute("href") === "#" + e.target.id); });
    });
  }, { rootMargin: "-45% 0px -50% 0px" });
  links.forEach(function (a) { var t = $(a.getAttribute("href")); if (t) sectionObs.observe(t); });
  var burger = $(".burger");
  burger.addEventListener("click", function () {
    var open = nav.classList.toggle("open");
    burger.setAttribute("aria-expanded", String(open));
  });
  links.forEach(function (a) { a.addEventListener("click", function () { nav.classList.remove("open"); burger.setAttribute("aria-expanded", "false"); }); });

  // — Contact —
  if (window.RAGORIA_CONTACT) {
    var href = "mailto:" + window.RAGORIA_CONTACT + "?subject=" + encodeURIComponent("Démonstration de Ragoria");
    $("#contact-btn").href = href;
  }

  // — Titre mot par mot —
  var h1 = $(".split");
  (function splitWords(node) {
    Array.prototype.slice.call(node.childNodes).forEach(function (child) {
      if (child.nodeType === 3) {
        var frag = document.createDocumentFragment();
        child.textContent.split(/(\s+)/).forEach(function (part) {
          if (!part) return;
          if (/^\s+$/.test(part)) { frag.appendChild(document.createTextNode(part)); return; }
          var span = document.createElement("span");
          span.className = "w"; span.textContent = part; frag.appendChild(span);
        });
        child.replaceWith(frag);
      } else if (child.nodeType === 1) splitWords(child);
    });
  })(h1);
  $$(".w", h1).forEach(function (w, i) { w.style.transitionDelay = 80 + i * 45 + "ms"; });

  // — Apparition au défilement —
  var revealObs = new IntersectionObserver(function (entries) {
    entries.forEach(function (e) { if (e.isIntersecting) { e.target.classList.add("in"); revealObs.unobserve(e.target); } });
  }, { threshold: 0.12 });

  function start() {
    h1.classList.add("in");
    $$(".reveal").forEach(function (el, i) { el.style.transitionDelay = (i % 4) * 80 + "ms"; revealObs.observe(el); });
    play(0);
  }

  // — Halo qui suit la souris, cartes, boutons magnétiques, inclinaison de la console —
  if (!reduce && matchMedia("(hover: hover)").matches) {
    var spot = $(".spot");
    addEventListener("pointermove", function (e) {
      spot.style.setProperty("--mx", e.clientX + "px");
      spot.style.setProperty("--my", e.clientY + "px");
    }, { passive: true });
    $$(".card").forEach(function (c) {
      c.addEventListener("pointermove", function (e) {
        var r = c.getBoundingClientRect();
        c.style.setProperty("--cx", e.clientX - r.left + "px");
        c.style.setProperty("--cy", e.clientY - r.top + "px");
      });
    });
    $$(".magnetic").forEach(function (b) {
      b.addEventListener("pointermove", function (e) {
        var r = b.getBoundingClientRect();
        b.style.transform = "translate(" + (e.clientX - r.left - r.width / 2) * 0.18 + "px," + (e.clientY - r.top - r.height / 2) * 0.28 + "px)";
      });
      b.addEventListener("pointerleave", function () { b.style.transform = ""; });
    });
    var consoleEl = $(".console");
    consoleEl.addEventListener("pointermove", function (e) {
      var r = consoleEl.getBoundingClientRect();
      var x = (e.clientX - r.left) / r.width - 0.5, y = (e.clientY - r.top) / r.height - 0.5;
      consoleEl.style.transform = "perspective(1200px) rotateY(" + x * 6 + "deg) rotateX(" + -y * 6 + "deg)";
    });
    consoleEl.addEventListener("pointerleave", function () { consoleEl.style.transform = ""; });
  }

  // — Démonstration interactive (documents fictifs) —
  var SCENARIOS = [
    {
      q: "Quel est le loyer mensuel prévu par le bail du siège ?", found: 3,
      a: ["p", "D'après le contrat de bail du siège, le loyer mensuel est fixé à **450 000 FCFA**[1], payable le 5 de chaque mois[1]."],
      src: [["contrat_bail_siege.pdf — page 2", "Article 2 – Loyer. Le loyer mensuel est fixé à 450 000 FCFA, payable le 5 de chaque mois."]]
    },
    {
      q: "Compare les deux contrats de bail.", found: 8,
      a: ["table", "Les deux baux diffèrent surtout par le loyer et le préavis :", [["Critère", "Bail du siège", "Bail de l'agence"], ["Loyer mensuel", "450 000 FCFA[1]", "280 000 FCFA[2]"], ["Durée", "3 ans[1]", "2 ans[2]"], ["Préavis", "3 mois[1]", "1 mois[2]"]]],
      src: [["contrat_bail_siege.pdf — pages 2-4", "Article 2 – Loyer… Article 7 – Préavis de trois (3) mois."], ["contrat_bail_agence.pdf — pages 1-3", "Le loyer est fixé à 280 000 FCFA… préavis d'un (1) mois."]]
    },
    {
      q: "Retrace la chronologie du dossier de crédit n° 2041.", found: 6,
      a: ["list", "Chronologie du dossier :", ["**12 janvier** — dépôt de la demande[1]", "**3 février** — avis favorable du comité de crédit[2]", "**10 février** — signature de la convention[3]", "**1er mars** — premier décaissement[3]"]],
      src: [["demande_credit_2041.pdf — page 1", "Demande déposée le 12 janvier…"], ["pv_comite_credit.docx — page 3", "Le comité émet un avis favorable le 3 février…"], ["convention_2041.pdf — pages 1 et 6", "Signée le 10 février… premier décaissement le 1er mars."]]
    },
    {
      q: "Quel est le salaire du directeur général ?", found: 0,
      a: ["refuse", "Les documents auxquels vous avez accès ne permettent pas de répondre à cette question."],
      src: []
    }
  ];
  var qEl = $("#c-q"), textEl = $("#c-text"), srcEl = $("#c-sources"), foundEl = $("#c-found");
  var steps = $$("#c-steps span"), chips = $$(".console-chips button");
  var timers = [], auto = true, current = 0;

  function md(s) {
    return s.replace(/&/g, "&amp;").replace(/</g, "&lt;")
      .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
      .replace(/\[(\d)\]/g, '<span class="cite">$1</span>');
  }
  function later(fn, ms) { timers.push(setTimeout(fn, ms)); }
  function clear() { timers.forEach(clearTimeout); timers = []; }
  function renderFinal(sc) {
    var a = sc.a, html = "";
    if (a[0] === "p") html = "<p>" + md(a[1]) + "</p>";
    if (a[0] === "refuse") html = '<div class="refuse">⚠ ' + md(a[1]) + "</div>";
    if (a[0] === "list") html = "<p>" + md(a[1]) + "</p><ul>" + a[2].map(function (x) { return "<li>" + md(x) + "</li>"; }).join("") + "</ul>";
    if (a[0] === "table") html = "<p>" + md(a[1]) + "</p><table><thead><tr>" + a[2][0].map(function (x) { return "<th>" + md(x) + "</th>"; }).join("") +
      "</tr></thead><tbody>" + a[2].slice(1).map(function (r) { return "<tr>" + r.map(function (x) { return "<td>" + md(x) + "</td>"; }).join("") + "</tr>"; }).join("") + "</tbody></table>";
    textEl.innerHTML = html;
  }
  function showSources(sc) {
    srcEl.innerHTML = "";
    sc.src.forEach(function (s, i) {
      later(function () {
        var d = document.createElement("div");
        d.className = "c-src";
        d.innerHTML = "<strong>" + (i + 1) + " · " + md(s[0]) + "</strong><blockquote>" + md(s[1]) + "</blockquote>";
        srcEl.appendChild(d);
      }, 250 + i * 260);
    });
  }
  function play(i) {
    clear(); current = i;
    var sc = SCENARIOS[i];
    chips.forEach(function (c, k) { c.setAttribute("aria-selected", String(k === i)); });
    qEl.textContent = sc.q; qEl.style.animation = "none"; void qEl.offsetWidth; qEl.style.animation = "";
    textEl.innerHTML = ""; srcEl.innerHTML = "";
    steps.forEach(function (s) { s.classList.remove("on", "busy"); });
    foundEl.textContent = "passages retenus";
    if (reduce) {
      steps.forEach(function (s) { s.classList.add("on"); });
      foundEl.textContent = sc.found ? sc.found + " passages retenus" : "aucun passage pertinent";
      renderFinal(sc); showSources(sc); return;
    }
    steps[0].classList.add("busy");
    later(function () { steps[0].classList.replace("busy", "on"); steps[1].classList.add("busy"); }, 700);
    later(function () {
      steps[1].classList.replace("busy", "on");
      foundEl.textContent = sc.found ? sc.found + " passages retenus" : "aucun passage pertinent";
      steps[2].classList.add("busy");
      var plain = (sc.a[0] === "table" || sc.a[0] === "list" ? sc.a[1] : sc.a[1]).replace(/\*\*|\[\d\]/g, "");
      var n = 0;
      (function type() {
        n += 3;
        textEl.innerHTML = "<p>" + plain.slice(0, n).replace(/&/g, "&amp;").replace(/</g, "&lt;") + '<span class="caret"></span></p>';
        if (n < plain.length) later(type, 28);
        else later(function () {
          renderFinal(sc); steps[2].classList.replace("busy", "on"); showSources(sc);
          if (auto) later(function () { play((current + 1) % SCENARIOS.length); }, 6500 + sc.src.length * 600);
        }, 200);
      })();
    }, 1400);
  }
  chips.forEach(function (c, k) { c.addEventListener("click", function () { auto = false; play(k); }); });
  // La démonstration ne tourne que lorsqu'elle est visible.
  new IntersectionObserver(function (entries) {
    entries.forEach(function (e) { if (!e.isIntersecting && auto) clear(); else if (e.isIntersecting && auto && !timers.length && !document.body.classList.contains("loading")) play(current); });
  }, { threshold: 0.2 }).observe($("#demo"));

  // — Récit au défilement —
  var visual = $("#story-visual"), label = $("#sv-label");
  var LABELS = ["Sources connectées", "Indexation et OCR", "Droits appliqués", "Réponse prouvée"];
  var storyObs = new IntersectionObserver(function (entries) {
    entries.forEach(function (e) {
      if (!e.isIntersecting) return;
      var s = e.target.getAttribute("data-step");
      $$(".story-step").forEach(function (x) { x.classList.toggle("on", x === e.target); });
      if (visual.getAttribute("data-step") !== s) { visual.setAttribute("data-step", s); label.textContent = LABELS[+s]; }
    });
  }, { rootMargin: "-45% 0px -45% 0px" });
  $$(".story-step").forEach(function (s) { storyObs.observe(s); });

  // — Comparateur —
  var toggle = $(".toggle"), versus = $(".versus");
  function side(name) {
    toggle.setAttribute("data-side", name); versus.setAttribute("data-side", name);
    $$("button", toggle).forEach(function (b) { b.setAttribute("aria-selected", String(b.getAttribute("data-side") === name)); });
    $$(".vs-row b", versus).forEach(function (b) { b.innerHTML = "<span>" + b.getAttribute("data-" + name) + "</span>"; });
  }
  $$("button", toggle).forEach(function (b) { b.addEventListener("click", function () { side(b.getAttribute("data-side")); }); });
  side("ragoria");

  // — Offres —
  var tabs = $$(".tabs button"), panels = $$(".plan-panel");
  tabs.forEach(function (t) {
    t.addEventListener("click", function () {
      var k = t.getAttribute("data-plan");
      tabs.forEach(function (x) { x.setAttribute("aria-selected", String(x === t)); });
      panels.forEach(function (p) { p.hidden = p.getAttribute("data-plan") !== k; });
    });
  });

  // — Parallaxe des captures —
  var frames = $(".frames"), back = $(".f-back"), front = $(".f-front");
  function parallax() {
    if (reduce || !frames) return;
    var r = frames.getBoundingClientRect(), k = (r.top + r.height / 2 - innerHeight / 2) / innerHeight;
    if (Math.abs(k) > 1.2) return;
    back.style.transform = "rotateY(-8deg) rotateX(4deg) translateZ(-60px) translateY(" + k * 60 + "px)";
    front.style.transform = "rotateY(6deg) rotateX(3deg) translateY(" + k * -40 + "px)";
  }
  onScroll();

  // — Téléchargement : dernière version publiée sur GitHub (préversions comprises) —
  (function download() {
    var btn = $("#dl-btn"), label = $("#dl-label"), meta = $("#dl-meta");
    if (!btn) return;
    function soon() {
      btn.setAttribute("data-state", "soon"); btn.removeAttribute("href"); btn.setAttribute("aria-disabled", "true");
      label.textContent = "Bientôt disponible";
    }
    fetch("https://api.github.com/repos/DanitechChabi/universal-rag-engine/releases?per_page=10", { headers: { Accept: "application/vnd.github+json" } })
      .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
      .then(function (releases) {
        for (var i = 0; i < releases.length; i++) {
          var rel = releases[i];
          if (rel.draft) continue;
          var asset = (rel.assets || []).filter(function (a) { return /-setup\.exe$/i.test(a.name); })[0];
          if (!asset) continue;
          btn.href = asset.browser_download_url; btn.setAttribute("data-state", "ready"); btn.setAttribute("download", "");
          label.textContent = "Télécharger";
          var version = (rel.tag_name || "").replace(/^v/, "").split("-")[0];
          meta.textContent = (rel.prerelease ? "Préversion " : "Version ") + version + " · " + Math.round(asset.size / 1048576) + " Mo";
          return;
        }
        soon();
      })
      .catch(function () { /* GitHub injoignable : le lien vers la page des versions reste en place */ btn.setAttribute("data-state", "ready"); });
  })();
})();
