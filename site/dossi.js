// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
/* Dossi, l'assistante du site (ADR-0139) : son dessin, ses gestes et sa voix. Rien à télécharger d'autre : elle est dessinée par le
   navigateur, et parle avec la voix de l'appareil. Chaque geste est un réglage (ouverture de la bouche, regard, feuille levée…) que
   des ressorts rejoignent ; au repos, plus rien ne tourne. tools/site/pages.mjs en tire les images fixes (site/dossi.svg). */
(function (global) {
  "use strict";
  var ENCRE = "#1b1613", TRESSE = "#4a3c32", PEAU = "#93593b", OMBRE = "#7a452d", CLAIR = "#a86f4e", JAUNE = "#f5b82e", DORE = "#dd9f1b", COUTURE = "#9a6704", PAPIER = "#fffdf8";
  var VISAGE = "M80 106C79.5 125 82.5 139 93 152C102 162.500 111 168 120 168C129 168 138 162.500 147 152C157.500 139 160.500 125 160 106C159 84 145 66 120 66C95 66 81 84 80 106Z";
  var COIFFE = "M72 128C62 92 78 50 121 49C164 50 179 92 168 130C164 134 160 130 160 124L161 112C158 98 150 86 136 80C124 75 113 74 107 72C99 80 86 90 79 112L80 124C80 130 76 133 72 128Z";

  /* ——— Les gestes : o, l, s la bouche (ouverte, large, sourire) ; y les paupières ; rx, ry le regard ; b les sourcils, bi leur pli ;
     t la tête penchée ; hx, hy la tête tournée, baissée ; f la feuille levée ; h la phrase surlignée. ——— */
  var REPOS = { o: 0.15, l: 1, s: 1, y: 1, rx: 0, ry: 0, b: 0, bi: 0, t: -3, hx: 0, hy: 0, f: 0, h: 0 };
  var GESTES = {
    repos: {},
    accueille: { o: 0.46, l: 1.13, s: 1.12, b: -1.8, t: -5 },
    ecoute: { o: 0.06, s: 0.9, b: -1, ry: 3.1, rx: -0.8, t: 1, hy: 1.6, hx: -0.4 },
    cherche: { o: 0, s: 0.55, l: 0.95, y: 0.86, ry: 3.7, b: 0.4, t: 1, hy: 2.2, f: 1 },
    montre: { o: 0.44, l: 1.12, s: 1.12, b: -2.6, t: -4, f: 1.08, h: 1 },
    desolee: { o: 0, s: 0.12, l: 0.92, b: -0.6, bi: 2.4, t: 3.5, hy: 1, ry: 0.6 },
    ravie: { o: 0.5, l: 1.15, s: 1.2, b: -2.2, y: 0.06, t: -5, hy: 1 },
  };
  function geste(nom) { return Object.assign({}, REPOS, GESTES[nom]); }

  /* ——— Le dessin ——— */
  function f(v) { return String(Math.round(v * 10) / 10); }
  /** Les quatre formes de la bouche : lèvre du bas, lèvre du haut, intérieur, dents. */
  function bouche(o, l, s) {
    var y = 150, W = 13.6 * l, g = f(120 - W), d = f(120 + W), yc = y - 3.4 * s, c = f(yc), h = y + 1.5 * s - o * 1.5, b = h + o * 12, t = Math.min(4.6, o * 9), H = (h - yc) * 0.33, m = f(yc + (h - yc) * 0.5);
    function arc(yy, k) { var a = f(yy + (yy - yc) * 0.33); return "C" + f(120 + W * k) + " " + a + " " + f(120 - W * k) + " " + a + " " + g + " " + c + "Z"; }
    var haut = "M" + g + " " + c + "C" + f(120 - W * 0.6) + " " + f(yc - 0.8) + " 113.5 " + f(y - 4.6 - o) + " 116 " + f(y - 4.3 - o) + "C118 " + f(y - 4 - o) + " 119 " + f(y - 3.1 - o) + " 120 " + f(y - 3.1 - o) +
      "C121 " + f(y - 3.1 - o) + " 122 " + f(y - 4 - o) + " 124 " + f(y - 4.3 - o) + "C126.500 " + f(y - 4.6 - o) + " " + f(120 + W * 0.6) + " " + f(yc - 0.8) + " " + d + " " + c;
    return [haut + arc(b + 5.6 - o * 1.2, 0.58), haut + arc(h, 0.55),
      o < 0.04 ? "" : "M" + g + " " + c + "C" + f(120 - W * 0.55) + " " + f(h + H) + " " + f(120 + W * 0.55) + " " + f(h + H) + " " + d + " " + c + arc(b, 0.55),
      o < 0.1 ? "" : "M" + f(120 - W * 0.84) + " " + m + "C" + f(120 - W * 0.5) + " " + f(h + H) + " " + f(120 + W * 0.5) + " " + f(h + H) + " " + f(120 + W * 0.84) + " " + m + "C" + f(120 + W * 0.6) + " " + f(h + t + H) + " " + f(120 - W * 0.6) + " " + f(h + t + H) + " " + f(120 - W * 0.84) + " " + m + "Z"];
  }
  /** Une paupière descend vers le bord du bas : l'œil fermé sourit. Rend le blanc de l'œil, et le trait des cils. */
  function oeil(y) {
    var a = f(7.8 - 18.8 * y), b = f(8.6 - 17.2 * y);
    return ["M-11 1.800C-8 " + b + " 5 " + a + " 11 -.6C6.500 7.800 -6 8.600 -11 1.800Z", "M11 -.6C5 " + a + " -8 " + b + " -11.400 2L-13.800 " + f(2.6 - 3.6 * y)];
  }
  function sourcils(b, bi) { var e = f(97.5 + b + bi * 0.5), m = f(92.3 + b), i = f(94.5 + b - bi); return "M88.500 " + e + "C93.500 " + m + " 102 " + f(91.5 + b - bi * 0.6) + " 109.500 " + i + "M130.500 " + i + "C138 " + f(91.5 + b - bi * 0.6) + " 146.500 " + m + " 151.500 " + e; }
  /** Ce que chaque réglage change dans le dessin. Les tresses et les boucles suivent la tête avec un temps de retard (q). */
  function places(p, q) {
    var tete = "rotate(" + f(p.t) + " 120 172) translate(" + f(p.hx * 0.6) + " " + f(p.hy) + ")", o = oeil(p.y), m = bouche(Math.max(0, p.o), p.l, p.s), regard = "translate(" + f(p.rx) + " " + f(p.ry) + ")", balance = f((q - p.t) * 2.2);
    return {
      derriere: "rotate(" + f(q) + " 120 172) translate(" + f(-p.hx * 1.2) + " " + f(p.hy * 0.6) + ")", devant: "rotate(" + f(q) + " 120 172) translate(" + f(p.hx * 1.5) + " " + f(p.hy * 0.6) + ")",
      tete: tete, traits: "translate(" + f(p.hx * 2.2) + " " + f(p.hy * 0.5) + ")", front: "translate(" + f(p.hx * 0.7) + " 0)", b1: "rotate(" + balance + " 78 136)", b2: "rotate(" + balance + " 162 136)",
      v1: o[0], v2: o[0], e1: o[0], e2: o[0], c1: o[1], c2: o[1], p1: regard, p2: "scale(-1 1) " + regard, sourcils: sourcils(p.b, p.bi), m1: m[0], m2: m[1], m3: m[2], m4: m[3],
      feuille: "translate(0 " + f((1 - p.f) * 88) + ")", trait: f(Math.max(0, 1 - p.h) * 100) / 100, vue: [[14, 60], [34, 46], [212, 120], [206, 120]].map(function (c) { return f(c[0] + (c[1] - c[0]) * (p.z || 0)); }).join(" "),
    };
  }
  var serie = 0;
  /** o : { geste, vue: "buste" ou "visage", fixe (sans la veste ni la feuille, pour une petite image), langue, nom }. */
  function dessin(o) {
    o = o || {};
    var p0 = geste(o.geste), v, n = "dossi" + serie++;
    p0.z = o.vue === "visage" ? 1 : 0; v = places(p0, p0.t);
    function natte(d) { return '<path d="' + d + '" stroke="' + ENCRE + '" stroke-width="9.6"/><path d="' + d + '" stroke="' + TRESSE + '" stroke-width="5.200" stroke-dasharray="2.200 4.600"/>'; }
    function anneau(x, y, a) { return '<rect x="' + (x - 5.5) + '" y="' + (y - 2.6) + '" width="11" height="5.200" rx="2.200" fill="' + JAUNE + '" transform="rotate(' + a + " " + x + " " + y + ')"/>'; }
    function g(d, dedans, plus) { return '<g data-d="' + d + '" transform="' + v[d] + '"' + (plus || "") + ">" + dedans + "</g>"; }
    function p(d, couleur, plus) { return '<path data-d="' + d + '" d="' + v[d] + '"' + (couleur ? ' fill="' + couleur + '"' : "") + (plus || "") + "/>"; }
    function yeux(x, i, k) {
      return '<clipPath id="' + n + "-" + i + '">' + p("v" + i) + '</clipPath><g transform="translate(' + x + " 118.500) scale(" + k + ' 1)">' + p("e" + i, "#fffdf9") + '<g clip-path="url(#' + n + "-" + i + ')">' +
        g("p" + i, '<circle cy="-.9" r="6.600" fill="#54301b"/><circle cy="-.9" r="3.700" fill="#140c08"/><circle cx="2.300" cy="-3.500" r="2.100" fill="#fff"/><circle cx="-2.200" cy="1.800" r="1" fill="#fff" opacity=".7"/>') + "</g>" + p("c" + i, "", ' stroke="' + ENCRE + '" stroke-width="2.400"') + "</g>";
    }
    return '<svg xmlns="http://www.w3.org/2000/svg" data-d="vue" viewBox="' + v.vue + '" preserveAspectRatio="xMidYMax meet" fill="none" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">' +
      '<defs><clipPath id="' + n + '-v"><path d="' + VISAGE + '"/></clipPath><clipPath id="' + n + '-k"><path d="' + COIFFE + '"/></clipPath><clipPath id="' + n + '-c"><path d="M106 150V189C109 203 131 203 134 189V150Z"/></clipPath></defs>' +
      g("derriere", natte("M160 92C174 110 172 140 176 166S182 200 180 214") + natte("M156 96C166 118 163 146 166 170S170 196 168 208") + natte("M84 96C74 118 77 146 74 170S68 196 70 210") + natte("M152 110C160 130 155 158 159 206") + natte("M88 110C80 130 86 158 81 206")) +
      // La veste, le col, le badge : il dit son nom, et que c'est une IA.
      (o.fixe ? "" : '<path d="M97 190C98 180 104 177 120 177S142 180 143 190L140 204H100Z" fill="' + DORE + '"/><path d="M30 244C31 225 38 214 55 208C71 202.500 87 199 98 189C106 204 134 204 142 189C153 199 169 202.500 185 208C202 214 209 225 210 244Z" fill="' + JAUNE + '"/>' +
      '<path d="M180 206C200 212 209 223 210 244H183C187 230 186 216 180 206Z" fill="' + DORE + '" opacity=".5"/><path d="M100 188C100 208 107 230 120 246C133 230 140 208 140 188C134 198 106 198 100 188Z" fill="' + ENCRE + '"/>') +
      '<path d="M106 150V188C109 201 131 201 134 188V150Z" fill="' + PEAU + '"/><path clip-path="url(#' + n + '-c)" d="M98 158C108 179 130 181 142 162V148H98Z" fill="' + OMBRE + '"/>' +
      (o.fixe ? "" : '<path d="M98.500 187C89 194 84 203 84 213.500L98 212.500L92.500 222L119 246H100L70 240ZM141.500 187C151 194 156 203 156 213.500L142 212.500L147.500 222L121 246H140L170 240Z" fill="' + JAUNE + '"/>' +
      '<path d="M98.500 187C89 194 84 203 84 213.500L98 212.500L92.500 222L119 246M141.500 187C151 194 156 203 156 213.500L142 212.500L147.500 222L121 246" stroke="' + COUTURE + '" stroke-width="2"/>' +
      '<g transform="rotate(4 176 228)" font-family="Inter, system-ui, sans-serif" font-weight="700"><rect x="154" y="220" width="45" height="15" rx="3.500" fill="' + PAPIER + '"/><text x="158.500" y="230.700" font-size="8.600" fill="' + ENCRE + '">' + (o.nom || "Dossi") +
        '</text><rect x="185" y="223" width="10.500" height="9" rx="2.200" fill="' + ENCRE + '"/><text x="190.250" y="230" text-anchor="middle" font-size="6.200" fill="' + JAUNE + '">' + (o.langue === "en" ? "AI" : "IA") + "</text></g>") +
      g("tete", '<path d="M72 128C62 92 78 50 121 49C164 50 179 92 168 130C164 134 160 130 160 124L152 90H88L80 124C80 130 76 133 72 128Z" fill="' + ENCRE + '"/>' +
        '<path d="M82.500 113C77 110.500 73 115 74 124.500C75 133 80 139 85.500 137ZM157.500 113C163 110.500 167 115 166 124.500C165 133 160 139 154.500 137Z" fill="' + PEAU + '"/><path d="M80.500 119c-3.300-1-4.200 4.600-1 8.500M159.500 119c3.300-1 4.200 4.600 1 8.500" stroke="' + OMBRE + '" stroke-width="2"/>' +
        [["b1", 78], ["b2", 162]].map(function (b) { return g(b[0], '<circle cx="' + b[1] + '" cy="144" r="5.800" fill="' + JAUNE + '"/><circle cx="' + (b[1] - 1.8) + '" cy="142.200" r="1.600" fill="#fff" opacity=".9"/>'); }).join("") +
        '<path d="' + VISAGE + '" fill="' + PEAU + '"/><path clip-path="url(#' + n + '-v)" d="M157 84C158 112 152 140 126 172H170V84Z" fill="' + OMBRE + '" opacity=".6"/>' +
        g("front", '<path d="M79 112C77 92 84 70 102 62C124 54 152 62 160 86C162 94 162 104 161 112C158 98 150 86 136 80C124 75 113 74 107 72C99 80 86 90 79 112Z" fill="' + ENCRE + '"/><path clip-path="url(#' + n + '-k)" stroke="' + TRESSE + '" stroke-width="2.400" stroke-dasharray="1.200 3.900" d="M107 71C98 78 86 90 80 108M107 66C93 72 79 88 75 112M107 60C90 64 73 84 71 116M109 54C92 54 74 72 69 96M109 70C124 74 146 78 158 100M109 65C128 67 152 74 163 102M110 59C130 59 156 70 167 104M114 53C134 53 158 64 169 96"/><path d="M107.500 72C107.500 64 108.500 57 112 50" stroke="' + OMBRE + '" stroke-width="1.800"/>') +
        g("traits", '<g fill="#d2694a" opacity=".32"><ellipse cx="94" cy="140" rx="8.500" ry="5"/><ellipse cx="146" cy="140" rx="8.500" ry="5"/></g><path d="M122 117C123 125 127 130 127.500 135C125 138.500 121 139 118 138.500C121 133 121 125 122 117Z" fill="' + OMBRE + '" opacity=".7"/><path d="M113.500 135C114.500 138 117 138.500 120 138.500S125.500 138 126.500 135" stroke="#5a2e1b" stroke-width="2.100"/>' +
          '<g fill="#fff" fill-opacity=".09"><circle cx="100.500" cy="119" r="18"/><circle cx="139.500" cy="119" r="18"/></g>' + yeux(100.8, 1, 1) + yeux(139.2, 2, -1) + p("sourcils", "", ' stroke="' + ENCRE + '" stroke-width="3"') +
          '<path d="M118.500 119A18 18 0 1 0 82.500 119A18 18 0 1 0 118.500 119M157.500 119A18 18 0 1 0 121.500 119A18 18 0 1 0 157.500 119M118.300 117C119.300 115 120.700 115 121.700 117M82.700 116L78 114M157.300 116L162 114" stroke="' + ENCRE + '" stroke-width="2.300"/><path d="M87 114C88.500 109.500 92 106.500 95.500 105.500M126 114C127.500 109.500 131 106.500 134.500 105.500" stroke="#fff" stroke-width="1.900" opacity=".65"/>' +
          p("m1", "#a4503e") + p("m2", "#883d2f") + p("m3", "#3d120f") + p("m4", PAPIER))) +
      g("devant", natte("M80 100C66 122 70 148 64 172S54 206 58 226") + natte("M77 92C62 112 62 140 56 162S46 196 48 214") + anneau(66.5, 160, 14) + anneau(51, 186, 14) + anneau(177, 176, -8)) +
      (o.fixe ? "" : g("feuille", '<path d="M40 250C42 232 50 222 62 214L80 236L70 252Z" fill="' + JAUNE + '"/><path d="M200 250C198 232 190 222 178 214L160 236L170 252Z" fill="' + DORE + '"/><path d="M60 216C60 206 68 200 78 202L84 230C76 234 64 228 60 216ZM180 216C180 206 172 200 162 202L156 230C164 234 176 228 180 216Z" fill="' + PEAU + '"/>' +
        '<path d="M72 178L160 174L170 183L172 250H68Z" fill="' + PAPIER + '"/><path d="M160 174L161 184L170 183Z" fill="#e9dfc6"/><path d="M84 190L128 188M84 224L140 222M84 236L152 234" stroke="#d6cdb8" stroke-width="4"/>' +
        '<path data-d="trait" d="M84 201L154 198" pathLength="1" stroke="' + JAUNE + '" stroke-width="9" stroke-dasharray="1 1.200" stroke-linecap="butt" stroke-dashoffset="' + v.trait + '"/><path d="M84 201L154 198M84 212L132 210" stroke="#b9ae95" stroke-width="4"/>' +
        '<path d="M62 218C66 210 76 206 84 207C88 208 87 214 83 215C77 216 72 219 69 224ZM178 218C174 210 164 206 156 207C152 208 153 214 157 215C163 216 168 219 171 224Z" fill="' + CLAIR + '"/>')) + "</svg>";
  }

  /* ——— Les gestes, animés ——— */
  function calme() { return Boolean(global.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches); }
  // Raideur et frein de chaque ressort : le regard file, la feuille prend son élan, les tresses traînent.
  var RESSORTS = { o: [420, 34], l: [420, 34], s: [260, 28], y: [1300, 66], rx: [320, 32], ry: [320, 32], b: [240, 22], bi: [200, 24], t: [90, 13], hx: [110, 17], hy: [130, 18], f: [120, 15], h: [46, 13], z: [150, 24] };
  /** Pose Dossi dans un élément de la page. Rend de quoi la faire bouger. */
  function poser(el, o) {
    o = o || {};
    el.innerHTML = dessin(o);
    var nom = o.geste || "repos", vue = o.vue === "visage" ? 1 : 0, cible = viser(nom), p = viser(nom), v = {}, q = p.t, vq = 0, parts = {}, mis = {}, tourne = 0, avant = 0, cligne = 0, mots = null, lecture = 0, suite = 0, moi;
    function viser(n) { var c = geste(n); c.z = vue; return c; }
    Object.keys(p).forEach(function (k) { v[k] = 0; });
    [].forEach.call(el.querySelectorAll("[data-d]"), function (x) { parts[x.getAttribute("data-d")] = x; });

    function ecrire() {
      var n = places(p, q);
      Object.keys(n).forEach(function (k) {
        if (!parts[k] || mis[k] === n[k]) return;
        mis[k] = n[k];
        parts[k].setAttribute(k === "trait" ? "stroke-dashoffset" : k === "vue" ? "viewBox" : parts[k].tagName === "g" ? "transform" : "d", n[k]);
      });
    }
    function pas(t) {
      tourne = 0;
      if (!el.isConnected) { arreter(); return; }
      var reste = Math.min(0.05, (t - (avant || t)) / 1000), bouge = false, dt;
      avant = t;
      if (mots) { var s = mots(t); if (s) { cible.o = s[0]; cible.l = s[1]; } else { mots = null; cible.o = geste(nom).o; cible.l = geste(nom).l; } bouge = true; }
      if (lecture) { cible.rx = Math.sin((t - lecture) / 330) * 3.2; cible.ry = 3.5 + ((t - lecture) % 4200) / 4200 * 1.2; bouge = true; } // ses yeux suivent les lignes
      for (; reste > 0; reste -= dt) { // des pas courts : un ressort raide s'emballerait
        dt = Math.min(reste, 1 / 120);
        Object.keys(p).forEach(function (k) { var r = RESSORTS[k]; v[k] += ((cible[k] - p[k]) * r[0] - v[k] * r[1]) * dt; p[k] += v[k] * dt; });
        vq += ((p.t - q) * 70 - vq * 7) * dt; q += vq * dt;
      }
      p.y = Math.max(0, Math.min(1.05, p.y));
      Object.keys(p).forEach(function (k) { if (Math.abs(cible[k] - p[k]) > 0.004 || Math.abs(v[k]) > 0.02) bouge = true; });
      if (Math.abs(p.t - q) > 0.02 || Math.abs(vq) > 0.05) bouge = true;
      ecrire();
      if (bouge) tourne = requestAnimationFrame(pas); else avant = 0;
    }
    function reveiller() {
      if (calme()) { p = Object.assign({}, cible); q = p.t; ecrire(); return; }
      if (!tourne) { avant = 0; tourne = requestAnimationFrame(pas); }
    }
    /** Un clin d'œil de temps en temps, et un regard ailleurs : sans cela, elle aurait l'air d'une image. */
    function cligner() {
      clearTimeout(cligne);
      if (calme()) return;
      cligne = setTimeout(function () {
        if (!el.isConnected) return;
        if (!document.hidden && nom !== "ravie") {
          var y = geste(nom).y;
          cible.y = 0; reveiller();
          setTimeout(function () { cible.y = y; reveiller(); }, 110);
          if (nom === "repos" && !mots && Math.random() < 0.34) { cible.rx = (Math.random() - 0.5) * 5; cible.hx = cible.rx * 0.18; setTimeout(function () { if (nom === "repos") { cible.rx = cible.hx = 0; reveiller(); } }, 900 + Math.random() * 700); }
        }
        cligner();
      }, 2300 + Math.random() * 3400);
    }
    function arreter() { clearTimeout(cligne); clearTimeout(suite); cancelAnimationFrame(tourne); tourne = 0; mots = null; lecture = 0; }
    moi = {
      /** Change de geste ; `puis`, celui qui suit après `ms`. */
      geste: function (n, puis, ms) {
        clearTimeout(suite);
        nom = n; cible = viser(n); lecture = n === "cherche" && !calme() ? performance.now() : 0;
        reveiller();
        if (puis) suite = setTimeout(function () { if (el.isConnected) moi.geste(puis); }, ms || 1600);
        return moi;
      },
      /** De la taille au visage seul, et retour. */
      cadrer: function (c) { vue = c === "visage" ? 1 : 0; if (cible.z !== vue) { cible.z = vue; reveiller(); } return moi; },
      /** Regarde vers un point de la page. */
      regarder: function (x, y) {
        if (nom !== "repos" && nom !== "accueille") return;
        var r = el.getBoundingClientRect(), a = Math.max(-1, Math.min(1, (x - r.left - r.width / 2) / 260)), b = Math.max(-1, Math.min(1, (y - r.top - r.height / 2) / 220));
        cible.rx = a * 3.4; cible.ry = b * 2.8; cible.hx = a; cible.hy = Math.max(0, b * 1.2); reveiller();
      },
      /** Ses lèvres suivent un texte. `levres(t)` rend la bouche à l'instant t, ou rien quand elle a fini. */
      levres: function (fonction) { mots = calme() ? null : fonction; reveiller(); },
      dit: function (ms) { var fin = performance.now() + ms; moi.levres(function (t) { return t > fin ? null : forme(CHAR[Math.floor(t / 96) % CHAR.length]); }); },
      arreter: arreter,
      nom: function () { return nom; },
    };
    cligner();
    return moi;
  }

  /* ——— Sa voix : celle de l'appareil ——— */
  var CHAR = "aboirelauminetoupa", FORMES = { a: [0.72, 1], e: [0.42, 1.04], i: [0.26, 1.14], o: [0.58, 0.8], u: [0.34, 0.68], m: [0, 0.96], f: [0.1, 1], x: [0.24, 1] };
  function forme(c) { return FORMES[/[aàâ]/i.test(c) ? "a" : /[eéèêë]/i.test(c) ? "e" : /[iîïy]/i.test(c) ? "i" : /[oôœ]/i.test(c) ? "o" : /[uùûw]/i.test(c) ? "u" : /[mbp]/i.test(c) ? "m" : /[fv]/i.test(c) ? "f" : "x"]; }
  var DOUCES = /denise|eloise|vivienne|brigitte|am[eé]lie|audrey|aur[eé]lie|marie|julie|hortense|google fran|jenny|aria|ava|samantha|sonia|libby|emma|michelle|google uk english female|google us english/i, BELLES = /natural|neural|online|premium|enhanced|google/i;
  /** La meilleure voix de l'appareil dans cette langue, ou rien. */
  function voix(langue) {
    if (!global.speechSynthesis || !global.SpeechSynthesisUtterance) return null;
    return speechSynthesis.getVoices().filter(function (x) { return x.lang.slice(0, 2).toLowerCase() === langue; }).map(function (x) {
      return { x: x, n: (DOUCES.test(x.name) ? 4 : 0) + (BELLES.test(x.name) ? 3 : 0) + (/^(?:fr-FR|en-GB|en-US)$/i.test(x.lang.replace("_", "-")) ? 1 : 0) };
    }).sort(function (a, b) { return b.n - a.n; }).map(function (y) { return y.x; })[0] || null;
  }
  /** Un texte écrit ne se lit pas tel quel : « 12 000 FCFA », « 16 Go », « 24 h ». */
  function oral(t, langue) {
    t = String(t).replace(/\*\*/g, "").replace(/[\u00a0\u202f]/g, " ").replace(/(\d) (?=\d{3}\b)/g, "$1").replace(/[«»“”]/g, "");
    return langue === "en" ? t.replace(/FCFA (\d+)/g, "$1 CFA francs").replace(/\bGB\b/g, "gigabytes").replace(/\$ ?(\d+)/g, "$1 dollars")
      : t.replace(/\bFCFA\b/g, "francs CFA").replace(/(\d+) ?\$/g, "$1 dollars").replace(/(\d) ?Go\b/g, "$1 gigas").replace(/(\d) ?Mo\b/g, "$1 mégas").replace(/(\d) h\b/g, "$1 heures").replace(/\bGED\b/g, "G E D");
  }
  var parole = 0;
  function taire() { parole++; if (global.speechSynthesis) speechSynthesis.cancel(); }
  /** Lit un texte à voix haute, phrase par phrase, et fait bouger ses lèvres au même rythme. */
  function parler(moi, texte, langue, fin) {
    var x = voix(langue), phrases = oral(texte, langue).match(/[^.!?…]+(?:[.!?…]+(?!\d)|$)/g) || [], i = 0, tour;
    taire(); tour = parole;
    function finir() { if (tour !== parole) return; moi.levres(null); fin(); }
    (function suivante() {
      if (tour !== parole) return;
      var phrase = (phrases[i++] || "").trim();
      if (!phrase) { if (i > phrases.length) finir(); else suivante(); return; }
      var u = new SpeechSynthesisUtterance(phrase), pos = 0, t0 = 0;
      u.lang = x ? x.lang : langue; if (x) u.voice = x; u.pitch = 1.06;
      u.onstart = function () { t0 = performance.now(); moi.levres(function (t) { var k = pos + Math.floor((t - t0) / 66); return tour !== parole ? null : k < phrase.length && /[a-zà-ÿœ0-9]/i.test(phrase[k]) ? forme(phrase[k]) : [0.05, 1]; }); };
      u.onboundary = function (e) { if (e.charIndex >= 0) { pos = e.charIndex; t0 = performance.now(); } };
      u.onend = suivante; u.onerror = function (e) { if (e.error === "interrupted" || e.error === "canceled") return; finir(); };
      speechSynthesis.speak(u);
    })();
    return taire;
  }

  global.RagoriaDossi = { dessin: dessin, poser: poser, voix: voix, parler: parler, taire: taire, oral: oral, gestes: Object.keys(GESTES) };
})(window);
