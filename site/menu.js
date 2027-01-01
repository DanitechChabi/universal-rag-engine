// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
/* En-tête du site, commun à toutes les pages (ADR-0123) : barre du haut, menu du téléphone, menus en colonnes. */
(function () {
  "use strict";
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  var EN = document.documentElement.lang === "en";
  var nav = $("#nav"), burger = $(".burger"), menu = $("#menu-mobile");
  if (!nav || !burger || !menu) return;

  function onScroll() { nav.classList.toggle("scrolled", window.scrollY > 8); }
  window.addEventListener("scroll", onScroll, { passive: true });
  requestAnimationFrame(onScroll); // à l'image suivante : lire la position tout de suite obligerait à calculer la page deux fois

  function setMenu(open) {
    burger.setAttribute("aria-expanded", String(open));
    burger.setAttribute("aria-label", open ? (EN ? "Close menu" : "Fermer le menu") : (EN ? "Open menu" : "Ouvrir le menu"));
    menu.hidden = !open;
  }
  burger.addEventListener("click", function () { setMenu(menu.hidden); });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape" && !menu.hidden) { setMenu(false); burger.focus(); } });
  window.addEventListener("resize", function () { if (window.innerWidth > 1060 && !menu.hidden) setMenu(false); });

  /* Menus en colonnes (Produit, Votre métier, Développeurs)
     Ordinateur : s'ouvrent au clic ou au survol, sous la barre du haut ; un seul à la fois.
     Téléphone et tablette : chaque bloc est déplacé dans le menu et s'ouvre comme un accordéon. */
  var small = window.matchMedia("(max-width: 1060px)");
  var hoverable = window.matchMedia("(hover: hover) and (pointer: fine)");
  var allMegas = [];
  $$(".mega").forEach(function (mega) {
    var id = mega.id;
    var deskBtn = $('.nav-drop[aria-controls="' + id + '"]'), mBtn = $('.mm-drop[aria-controls="' + id + '"]');
    if (!deskBtn) return;
    var dropBtns = [deskBtn, mBtn].filter(Boolean), slot = mBtn ? mBtn.nextElementSibling : null;
    var timer = null, openedAt = 0, hush = false;
    function align() {
      // Le menu étroit se place sous son bouton, sans sortir de l'écran.
      if (!mega.classList.contains("mega-2")) return;
      if (small.matches) { mega.style.left = ""; return; }
      var nr = nav.getBoundingClientRect(), br = deskBtn.getBoundingClientRect(), w = mega.offsetWidth;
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
      else if (mega.parentNode !== nav) nav.appendChild(mega);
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
        // Après un choix, le menu reste fermé tant que la souris n'en est pas sortie.
        clearTimeout(timer); hush = true;
        setMega(false);
      });
    });
  });
  // Un lien choisi referme le menu du téléphone, y compris ceux des blocs qui viennent d'y être déplacés.
  menu.addEventListener("click", function (e) { if (e.target.closest("a")) setMenu(false); });
})();
