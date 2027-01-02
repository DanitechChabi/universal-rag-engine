// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
/* « Et avec un document à vous ? » (ADR-0132) : la personne choisit un PDF, un Word ou un texte, le navigateur le lit, et la
   page retrouve les passages qui répondent à sa question, ou relève les dates, les montants et les délais. Aucune IA ici, et
   rien n'est envoyé : ce fichier n'écrit à aucune adresse. Chargé quand quelqu'un touche « Choisir un fichier ». */
(function (global) {
  "use strict";
  var O = global.RagoriaEssai.outils;
  var PAGES_MAX = 300, POIDS_MAX = 25 * 1024 * 1024, atelier = null;

  /* ——— Lire ———  Un document lu : { nom, pages: [[paragraphe…]…], numeros, total, vides, pdf } */

  /** Les fragments d'une page PDF, rassemblés en lignes puis en paragraphes. */
  function paragraphes(items) {
    var lignes = [], l = null;
    items.forEach(function (i) {
      if (typeof i.str !== "string" || (!l && !i.str.trim())) return;
      var x = i.transform[4], y = i.transform[5], h = i.height || Math.abs(i.transform[3]) || 10;
      // Une page scannée de travers monte ou descend le long de la ligne : chaque mot se compare au précédent.
      if (l && Math.abs(y - l.la) < l.h * 0.5 && x > l.fin - l.h * 3) {
        l.t += (x - l.fin > h * 0.17 && !/\s$/.test(l.t) && !/^\s/.test(i.str) ? " " : "") + i.str;
        l.fin = Math.max(l.fin, x + i.width);
        l.la = y;
      } else if (i.str.trim()) {
        l = { y: y, la: y, h: h, t: i.str, fin: x + i.width };
        lignes.push(l);
      }
    });
    // Le bord droit et l'écart ordinaire entre deux lignes : ceux de la page, car un scan reconnu donne à chaque ligne sa propre taille.
    var bord = lignes.reduce(function (m, x) { return Math.max(m, x.fin); }, 0), blocs = [], avant = null;
    var ecarts = lignes.map(function (x, i) { return i ? lignes[i - 1].y - x.y : 0; }).filter(function (e) { return e > 4 && e < 60; }).sort(function (a, b) { return a - b; });
    var pas = ecarts[Math.floor(ecarts.length * 0.4)] || 14;
    lignes.forEach(function (x) {
      var t = x.t.replace(/\s+/g, " ").trim(), suite = false;
      if (avant) {
        var ecart = avant.y - x.y, haut = Math.max(avant.h, x.h), dit = avant.t.trim(), minuscule = /^[a-zà-ÿ(«,;:0-9]/.test(t);
        // Même paragraphe : lignes serrées, tailles proches, et la ligne d'avant allait jusqu'au bord ou s'arrêtait en pleine phrase.
        suite = ecart > 0 && ecart < Math.max(haut * 1.6, pas * 1.35) && Math.min(avant.h, x.h) > haut * (minuscule ? 0.6 : 0.85) &&
          !/^(?:[-•·–▪◦]|\(?\d{1,2}[.)]\s|article\b|annexe\b|chapitre\b|section\b|titre\b)/i.test(t) &&
          (minuscule ? !/[.!?]$/.test(dit) || avant.fin > bord - haut * 5 : avant.fin > bord - haut * 5 && !/^(?:article|chapitre|section|titre)\b.{0,24}$/i.test(dit));
      }
      if (!suite) blocs.push(t);
      else {
        var k = blocs.length - 1;
        blocs[k] = /[a-zà-ÿ]-$/.test(blocs[k]) && /^[a-zà-ÿ]/.test(t) ? blocs[k].slice(0, -1) + t : blocs[k] + " " + t;
      }
      avant = x;
    });
    return blocs.filter(Boolean);
  }

  /** L'en-tête et le pied repris sur la plupart des pages, et le numéro seul (« - 41 - »), ne disent rien : ils ne sont pas cherchés. */
  function sansRepetitions(pages) {
    pages = pages.map(function (p) { return p.filter(function (t, i) { return !((i < 2 || i > p.length - 3) && /^(?:page\s*)?\W*\d{1,4}(?:\s*(?:\/|sur|of|de)\s*\d{1,4})?\W*$/i.test(t)); }); });
    if (pages.length < 4) return pages;
    var vus = Object.create(null), cle = function (t) { return t.replace(/\d+/g, "#"); };
    pages.forEach(function (p) { [p[0], p[p.length - 1]].forEach(function (t) { if (t && t.length < 160) vus[cle(t)] = (vus[cle(t)] || 0) + 1; }); });
    return pages.map(function (p) {
      return p.filter(function (t, i) { return !((i === 0 || i === p.length - 1) && vus[cle(t)] > pages.length * 0.6); });
    });
  }

  /** Les fichiers d'une archive ZIP (un .docx en est une) ; `voulu` : le seul qu'on ouvre. */
  function dezipper(tampon, voulu) {
    var v = new DataView(tampon), n = v.byteLength, fin = n - 22;
    while (fin >= 0 && v.getUint32(fin, true) !== 0x06054b50) fin--;
    if (fin < 0) return Promise.reject(new Error("illisible"));
    var p = v.getUint32(fin + 16, true), nb = v.getUint16(fin + 10, true), nom = new TextDecoder();
    for (var i = 0; i < nb && p + 46 <= n; i++) {
      var long = v.getUint16(p + 28, true), ou = v.getUint32(p + 42, true);
      if (nom.decode(new Uint8Array(tampon, p + 46, long)) === voulu) {
        if (v.getUint32(p + 24, true) > 4 * POIDS_MAX) return Promise.reject(new Error("lourd")); // petit fichier, énorme une fois ouvert
        var debut = ou + 30 + v.getUint16(ou + 26, true) + v.getUint16(ou + 28, true), corps = new Uint8Array(tampon, debut, v.getUint32(p + 20, true));
        if (v.getUint16(p + 10, true) === 0) return Promise.resolve(nom.decode(corps));
        if (typeof DecompressionStream === "undefined") return Promise.reject(new Error("ancien"));
        return new Response(new Blob([corps]).stream().pipeThrough(new DecompressionStream("deflate-raw"))).text();
      }
      p += 46 + long + v.getUint16(p + 30, true) + v.getUint16(p + 32, true);
    }
    return Promise.reject(new Error("illisible"));
  }
  var ENTITES = { amp: "&", lt: "<", gt: ">", quot: '"', apos: "'" };
  function clair(s) { return s.replace(/&(?:#x([0-9a-f]+)|#(\d+)|(\w+));/gi, function (t, h, d, nom) { return h ? String.fromCodePoint(parseInt(h, 16)) : d ? String.fromCodePoint(+d) : ENTITES[nom] || t; }); }
  /** Le texte d'un document Word. Ses pages sont celles que Word avait calculées en l'enregistrant. */
  function motsDeWord(xml) {
    var pages = [[]], p = "", cellules = null, sauts = 0, dansTexte = false, titre = false, titres = {};
    function ranger() {
      var t = p.replace(/\s+/g, " ").trim();
      p = "";
      if (!t) return;
      if (cellules) cellules[cellules.length - 1] += (cellules[cellules.length - 1] ? " " : "") + t;
      else { if (titre) titres[pages.length - 1 + "," + pages[pages.length - 1].length] = 1; pages[pages.length - 1].push(t); }
    }
    function page() { sauts++; if (pages[pages.length - 1].length || p.trim()) pages.push([]); }
    xml.replace(/<(\/?)w:(p|pStyle|t|tr|tc|tab|br|cr|lastRenderedPageBreak)(\s[^>]*?)?(\/?)>|([^<]+)/g, function (_, ferme, nom, attributs, seul, texte) {
      if (texte !== undefined) { if (dansTexte) p += clair(texte); return ""; }
      if (nom === "t") dansTexte = !ferme && !seul;
      else if (nom === "p" && ferme) ranger();
      else if (nom === "p") titre = false;
      else if (nom === "pStyle") titre = /"(?:heading|titre|title) ?\d?"/i.test(attributs);
      else if (nom === "tr") { if (!ferme) cellules = []; else if (cellules) { var l = cellules.filter(Boolean).join(" | "); cellules = null; if (l) pages[pages.length - 1].push(l); } }
      else if (nom === "tc") { if (!ferme && cellules) cellules.push(""); }
      else if (nom === "tab" && !ferme) p += " ";
      else if ((nom === "br" || nom === "cr") && !ferme) { if (/w:type="page"/.test(attributs || "")) { if (!p.trim()) page(); } else p += " "; }
      else if (nom === "lastRenderedPageBreak") { if (!p.trim() && !cellules) page(); else sauts++; }
      return "";
    });
    return { pages: pages.filter(function (x) { return x.length; }), numeros: sauts > 0, titres: titres };
  }
  function texteNu(tampon) {
    var t;
    try { t = new TextDecoder("utf-8", { fatal: true }).decode(tampon); } catch (e) { t = new TextDecoder("windows-1252").decode(tampon); }
    return { pages: [t.replace(/\r\n?/g, "\n").split(/\n\s*\n|\n(?=\s*(?:[-•*#]|\d{1,2}[.)]|article\b))/i).map(function (x) { return x.replace(/\s+/g, " ").trim(); }).filter(Boolean)], numeros: false };
  }

  /** pdf.js et son ouvrier, gardés d'un document à l'autre : le suivant se lit sans internet. */
  function lecteurPdf(adresses) {
    return import(adresses.pdf).catch(function (e) { throw new Error(e && e.name === "SyntaxError" ? "ancien" : "reseau"); }).then(function (pdfjs) {
      pdfjs.GlobalWorkerOptions.workerSrc = adresses.ouvrier;
      atelier = atelier || new pdfjs.PDFWorker({ verbosity: 0 });
      return pdfjs;
    });
  }

  /** Lit un fichier. `dire(page, total)` suit la lecture. Erreurs : « format », « lourd », « scan », « code », « ancien », « illisible ». */
  function lire(fichier, dire, adresses) {
    var nom = fichier.name || "", ext = (nom.match(/\.(\w+)$/) || ["", ""])[1].toLowerCase();
    if (/^(?:jpe?g|png|webp|gif|heic|tiff?|bmp)$/.test(ext) || /^image\//.test(fichier.type || "")) return Promise.reject(new Error("photo"));
    if (!/^(?:pdf|docx|txt|md|csv)$/.test(ext)) return Promise.reject(new Error("format"));
    if (fichier.size > POIDS_MAX) return Promise.reject(new Error("lourd"));
    return fichier.arrayBuffer().then(function (tampon) {
      if (ext === "docx") return dezipper(tampon, "word/document.xml").then(motsDeWord);
      if (ext !== "pdf") return texteNu(tampon);
      return lecteurPdf(adresses).then(function (pdfjs) {
        return pdfjs.getDocument({ data: new Uint8Array(tampon), worker: atelier, isEvalSupported: false, useSystemFonts: true, useWasm: false, wasmUrl: adresses.images, verbosity: 0 }).promise;
      }).then(function (pdf) {
        var n = Math.min(pdf.numPages, PAGES_MAX), pages = [], vides = 0;
        return (function suivante(i) {
          // Le PDF reste ouvert : ses pages se dessinent quand la personne les demande.
          if (i > n) return { pages: sansRepetitions(pages), numeros: true, total: pdf.numPages, vides: vides, pdf: pdf };
          if (dire) dire(i, n);
          return pdf.getPage(i).then(function (p) { return p.getTextContent(); }).then(function (c) {
            var blocs = paragraphes(c.items);
            if (blocs.join("").length < 12) vides++;
            pages.push(blocs);
            return suivante(i + 1);
          });
        })(1);
      }, function (e) { throw e && e.name === "PasswordException" ? new Error("code") : e; });
    }).then(function (d) {
      d.nom = nom;
      d.total = d.total || d.pages.length;
      d.vides = d.vides || 0;
      if (!d.pages.some(function (p) { return p.length; })) { fermerPdf(d); throw new Error(ext === "pdf" ? "scan" : "illisible"); }
      return d;
    });
  }
  /** Rend la mémoire d'un document qu'on quitte. */
  function fermerPdf(d) { if (d && d.pdf) { d.pdf.loadingTask.destroy(); d.pdf = null; } }

  /* ——— Retrouver la phrase sur la vraie page ———  La méthode de l'application (ADR-0133), sur ce que pdf.js sait de la page. */

  /** Lettres et chiffres seulement : ni accents, ni espaces, ni traits d'union. « loca-⏎taire » vaut « locataire ». */
  function nu(t) { return t.toLowerCase().normalize("NFKD").replace(/œ/g, "oe").replace(/[^\p{L}\p{N}]+/gu, ""); }
  /** La largeur moyenne d'un caractère (entre Arial et Times), de l'espace au « ~ » : pdf.js ne donne que celle de la ligne entière. */
  var LARGEURS = "78addmi588be7877dddddddddd77eeecohhhigfji8bhfmijfjhffihohhf878cd8cdcdc8dd66c6kdddd8b7dciccca6ae";
  function large(c) { return parseInt(LARGEURS[c.normalize("NFD").charCodeAt(0) - 32] || (c === "’" ? "7" : "d"), 36); }
  /** Les mots d'une page, dans l'ordre du fichier, et leur place en pourcentage : [mot, gauche, haut, droite, bas]. */
  function motsDePage(items, vue) {
    var v = vue.transform, mots = [];
    items.forEach(function (i) {
      if (typeof i.str !== "string" || !i.str.trim()) return;
      var a = i.transform, x = v[0] * a[4] + v[2] * a[5] + v[4], y = v[1] * a[4] + v[3] * a[5] + v[5];
      var ux = v[0] * a[0] + v[2] * a[1], uy = v[1] * a[0] + v[3] * a[1], hx = v[0] * a[2] + v[2] * a[3], hy = v[1] * a[2] + v[3] * a[3];
      var sommes = [0];
      for (var k = 0; k < i.str.length; k++) sommes.push(sommes[k] + large(i.str[k]));
      var pas = i.width * vue.scale / (Math.sqrt(ux * ux + uy * uy) || 1) / sommes[i.str.length];
      i.str.replace(/\S+/g, function (mot, ou) {
        var d = sommes[ou] * pas, f = sommes[ou + mot.length] * pas, xs = [], ys = [];
        [[d, 0.9], [f, 0.9], [d, -0.24], [f, -0.24]].forEach(function (c) { xs.push(x + ux * c[0] + hx * c[1]); ys.push(y + uy * c[0] + hy * c[1]); });
        mots.push([mot, Math.min.apply(null, xs) / vue.width * 100, Math.min.apply(null, ys) / vue.height * 100, Math.max.apply(null, xs) / vue.width * 100, Math.max.apply(null, ys) / vue.height * 100]);
        return mot;
      });
    });
    return mots;
  }
  /** L'endroit le plus proche de `de` où se trouve ce morceau : la même somme revient parfois deux fois dans une page. */
  function pres(texte, morceau, de) {
    var apres = texte.indexOf(morceau, de), avant = texte.lastIndexOf(morceau, de);
    return apres < 0 || (avant >= 0 && de - avant < apres - de) ? avant : apres;
  }
  /** Où le texte de la page dit cette phrase : [début, fin] de chaque morceau, car une note ou un en-tête peut la couper. Rien s'il en manque trop. */
  function morceaux(texte, phrase, de) {
    var entier = phrase ? pres(texte, phrase, de) : -1, l = [], couvert = 0;
    if (entier >= 0) return [[entier, entier + phrase.length]];
    for (var i = 0; i + 12 <= phrase.length;) {
      if (texte.indexOf(phrase.slice(i, i + 12)) < 0) { i++; continue; }
      var sur = 12, plus = phrase.length - i;
      while (sur < plus) { var moitie = (sur + plus + 1) >> 1; if (texte.indexOf(phrase.slice(i, i + moitie)) >= 0) sur = moitie; else plus = moitie - 1; }
      var ou = pres(texte, phrase.slice(i, i + sur), de);
      l.push([ou, ou + sur]); couvert += sur; de = ou + sur; i += sur;
    }
    return couvert >= phrase.length * 0.6 ? l : [];
  }
  /** Les traits de surligneur d'un passage, un par ligne : [gauche, haut, droite, bas]. Aucun si la page ne dit pas cela. */
  function surligner(mots, blocs, r) {
    var texte = "", a = [], z = r.z === undefined ? r.b : r.z, seul = z === r.b, de = nu(blocs.slice(0, r.b).join("")).length, dernier = -1, lignes = [];
    mots.forEach(function (m, n) { var t = nu(m[0]); for (var k = 0; k < t.length; k++) a.push(n); texte += t; });
    for (var b = r.b; b <= z; b++) {
      morceaux(texte, nu(seul ? blocs[b].slice(r.d, r.f) : blocs[b]), de + (seul ? nu(blocs[b].slice(0, r.d)).length : 0)).forEach(function (t) {
        for (var n = t[0]; n < t[1]; n++) {
          if (a[n] === dernier) continue;
          dernier = a[n];
          var m = mots[dernier], l = lignes[lignes.length - 1];
          if (l && Math.abs(m[2] + m[4] - l[1] - l[3]) < Math.max(m[4] - m[2], l[3] - l[1]) && m[3] > l[0] && m[1] - l[2] < 15) { l[0] = Math.min(l[0], m[1]); l[1] = Math.min(l[1], m[2]); l[2] = Math.max(l[2], m[3]); l[3] = Math.max(l[3], m[4]); }
          else lignes.push([m[1], m[2], m[3], m[4]]);
        }
      });
      de += nu(blocs[b]).length;
    }
    return lignes;
  }
  /** Bords gauche et droit du texte, en pourcentage de la page : sans les taches d'un scan, lues comme des mots. */
  function bords(mots) {
    function tri(k) { return mots.map(function (m) { return m[k]; }).sort(function (x, y) { return x - y; }); }
    var n = mots.length, ecart = Math.floor(n * 0.03);
    return n ? [tri(1)[ecart], tri(3)[n - 1 - ecart]] : [0, 100];
  }
  /** Agrandissement de la page dans une fenêtre de `place` pixels : le texte sans ses marges, et des lettres encore lisibles. */
  function agrandir(mots, rapport, place) {
    if (!mots.length) return 1;
    var e = bords(mots), z = Math.min(1.8, Math.max(1, 100 / (e[1] - e[0] + 5))), hauts = mots.map(function (m) { return m[4] - m[2]; }).sort(function (x, y) { return x - y; });
    var lettres = hauts[mots.length >> 1] / 100 * place * rapport * z;
    return lettres < 6.5 ? Math.min(4, z * 9.5 / lettres) : z;
  }

  /* ——— Chercher ——— */
  var MOIS = "janvier|février|fevrier|mars|avril|mai|juin|juillet|août|aout|septembre|octobre|novembre|décembre|decembre|january|february|march|april|may|june|july|august|september|october|november|december";
  var NOMBRES = "un|une|deux|trois|quatre|cinq|six|sept|huit|neuf|dix|onze|douze|quinze|vingt|trente|quarante|quarante-cinq|soixante|quatre-vingt-dix|one|two|three|four|five|seven|eight|nine|ten|twelve|fifteen|thirty|sixty|ninety";
  var MOTIFS = {
    dates: new RegExp("(?:\\b(?:1er|1\\s?[°º]['’]?|[0-3]?\\d)(?:st|nd|rd|th)?\\s+(?:" + MOIS + ")(?:\\s+(?:19|20)\\d\\d)?|\\b(?:" + MOIS + ")\\s+(?:[0-3]?\\d(?:st|nd|rd|th)?,?\\s+)?(?:19|20)\\d\\d|\\b[0-3]?\\d[/.-][01]?\\d[/.-](?:(?:19|20)\\d\\d|\\d\\d)|\\b(?:19|20)\\d\\d-[01]\\d-[0-3]\\d)\\b", "gi"),
    // « cent millions (100 000 000) de francs CFA » s'écrit aussi dans les contrats et les décrets.
    montants: /(?:(?:\b\d{1,3}(?:[ \u00a0\u202f.,]\d{3})+|\b\d+)(?:[.,]\d{1,2})?\s*\)?\s*(?:(?:milliards?|millions?|billion|million)\s*)?(?:de\s+|d['’])?(?:F\s?\.?C\.?F\.?A\b|FCFA\b|XOF\b|XAF\b|francs?(?:\s+CFA)?\b|euros?\b|dollars?\b|USD\b|EUR\b|naira\b|[€$£])|(?:[€$£]|\b(?:FCFA|USD|EUR|XOF))\s?\d[\d ,.\u00a0\u202f]*\d)/gi,
    delais: new RegExp("(?:\\b\\d{1,3}|\\b(?:" + NOMBRES + "))(?:\\s*\\(\\s*\\d+\\s*\\))?\\s*(?:jours?|semaines?|mois|ans?|années?|heures?|days?|weeks?|months?|years?|hours?)(?:\\s+(?:ouvrables?|ouvrés?|francs?|calendaires?|working|business))?(?![\\p{L}])", "giu"),
    lieux: /(?:^|[^\p{L}])(?:magasin|travée|rayon|étagère|armoire|salle|bureau|bâtiment|rue|avenue|boulevard|quartier|carré|lot|ville|commune|situés?|situées?|sise?|siège|adresse|domicilié|demeurant|room|bay|shelf|street|road|district|building|located|address|headquarters)(?![\p{L}])/giu
  };
  // Mots qui disent la même chose dans un papier : la question emploie l'un, le document l'autre.
  var PROCHES = {
    fr: "loyer redevance mensualite|salaire remuneration traitement paie|prix montant cout tarif somme|preavis conge|resilier resiliation rupture denonciation|payer paiement paye payee paient versement verser reglement regler|vendeur cedant|acheteur acquereur|bailleur proprietaire|locataire preneur|salarie employe travailleur agent|travailler employer embauche|caution garantie depot|penalite amende sanction|reunion seance assemblee|adresse siege domicile|debut commence effet|fin echeance expire expiration terme|duree dure durer terme|responsable charge|dossier cote reference|boite carton|signataire signe signature|objet sujet|controler controle verifier|obtenu obtenir gagne remporte attribue adjudicataire titulaire|sous-louer sous-location|contrat bail convention accord|quitter partir depart resiliation preavis|minimum minimal moins|maximum maximal plafond",
    en: "rent lease|salary wage remuneration|price amount cost fee sum|terminate termination cancel cancellation|pay payment paid|seller vendor|buyer purchaser|landlord owner lessor|tenant lessee|employee worker staff|deposit guarantee|penalty fine sanction|meeting session|address headquarters|start begin commence effective|end expiry expire deadline|length duration term last|file reference|box|signed signature signatory|subject purpose|won win winner awarded awards|sublet subletting|contract agreement lease|leave leaving departure termination notice|minimum least|maximum most"
  };
  // Ce que la question attend : une somme, une date ou une durée. Le premier genre reconnu l'emporte.
  var ATTENDU = [
    [/combien de (?:temps|jours?|mois|semaines?|heures?|annees?)|duree|delai|preavis|quel age|how long|how many (?:days|weeks|months|years|hours)|notice|duration|period\b/, "delais"],
    [/combien (?:cout|ca|pa[iy]|fau|est|pour|je|on|il|doi|vaut)|montant|prix|cout|loyer|salaire|tarif|somme|seuil|amende|capital|how much|amount|price|cost|salary|rent\b|fee\b|fine\b/, "montants"],
    [/quand|date|echeance|depuis|jusqu|when|deadline|until|since/, "dates"],
    [/^(?:ou|where)\b|endroit|adresse|address/, "lieux"]
  ];
  var DIT_LE_GENRE = /^(?:montant|prix|cout|coute|coutent|couter|tarif|somme|combien|date|duree|dure|durer|delai|temps|age|amount|price|cost|sum|length|duration|long)$/;
  var VIDES = /^(?:qui|quoi|ou|who|where|whom|whose|definition|definir|signifie|mean|means|front|up)$/;
  var SIGNER = /^(?:qui|quand|ou|who|when|where|a quelle date|quelle date)\b.*\bsign|\bsignat(?:aires?|ory|ories)\b|^(?:la |the )?signatures?$/, SIGNATURE = /^(?:fait (?:a|le|en)\b|done (?:at|in|on)\b|signed (?:at|in|on|by)\b|lu et approuve|yours (?:sincerely|faithfully|truly)|sincerely|(?:best |kind )?regards|(?:bien )?cordialement|veuillez agreer|pour (?:le|la|l) (?:maire|ministre|prefet|president|presidente|directeur|directrice)\b)/;
  /** Ce qu'une recherche de mots ne sait pas faire : rédiger. C'est le travail de l'IA de Ragoria. */
  var REDIGER = /^(?:tu peux |peux tu |pouvez vous |can you |please )?(?:me |nous )?(?:resum|synthes|compar|tradui|redig|reformul|explique|summar|translat|rewrite|explain|draft)/;
  var DEFINIR = /qu est ce qu|c est quoi|que veut dire|definition|que signifie|definir|what is a|what does .* mean|definition of/;
  var ARTICLE = /^(?:article|art|chapitre|section|titre|annexe|clause|chapter|schedule|appendix)\b/i;
  var PLAN = ["partie|part", "livre|book", "titre|title", "chapitre|chapter", "section"].map(function (n) { return new RegExp("^(?:sous-)?(?:" + n + ")\\s+(?:[\\divxlc]+\\b|premi|uni|prelim|one|two|three)", "i"); });

  /** Les phrases du document, avec leur place exacte : { p: page, b: paragraphe, d: début, f: fin, t: texte }. */
  function phrases(doc) {
    if (doc.phrases) return doc.phrases;
    var l = [], plan = [], suite = -1;
    doc.pages.forEach(function (blocs, p) {
      // Une table des matières cite tous les sujets et n'en traite aucun.
      var renvois = blocs.filter(function (t) { return /\.{4,}|\s\d{1,3}$/.test(t); }).length, sommaire = blocs.length > 6 && renvois > blocs.length * 0.4, tete = null;
      blocs.forEach(function (t, b) {
        // Le plan du texte : sous « LIVRE 3, SOCIETE A RESPONSABILITE LIMITEE », tout parle de cette société sans la nommer.
        var court = t.length < 160, rang = court && !sommaire ? PLAN.findIndex(function (n) { return n.test(t); }) : -1;
        if (rang >= 0) { plan = plan.slice(0, rang); plan[rang] = t; suite = rang; }
        else if (suite >= 0 && court && t === t.toUpperCase() && /\p{L}{4}/u.test(t)) { plan = plan.slice(); plan[suite] += " " + t; }
        else suite = -1;
        var d = 0, bouts = t.split(/(?<=[.!?;])\s+(?=[A-ZÀ-ÝŒ0-9«"(–-])/), i = 0;
        while (i < bouts.length) {
          var x = bouts[i++];
          while (i < bouts.length && (x.length < 34 || /(?:^|\s)(?:M|Mme|Mlle|Me|Dr|Pr|art|al|n°|no|cf|etc|Mr|Mrs|p|St|Ste)\.$/i.test(x))) x += " " + bouts[i++];
          l.push({ p: p, b: b, d: d, f: d + x.length, t: x, sommaire: sommaire, tete: tete, plan: plan });
          d += x.length + 1;
        }
        // Ce qui annonce la suite : « Les seuils sont fixés ainsi : » vaut pour toute la liste, « Article 5. Loyer » pour ce qui le suit.
        var titre = t.length < 70 && (ARTICLE.test(t) || !/[.;,:]$|\||\d{2}/.test(t.replace(/^\d{1,2}(?:\.\d+)*[.)]?\s/, "")));
        if (titre) l[l.length - 1].titre = true;
        if (titre || /:$/.test(t)) tete = l.length - 1;
        else if (!/^(?:[-•·–▪◦]|\(?[\da-z]{1,2}[°.)])/i.test(t) && tete !== null && /:$/.test(l[tete].t)) tete = null;
      });
    });
    doc.phrases = l;
    return l;
  }
  /** Un mot de toutes les questions (« jour », « donner ») : il ne dit pas de quoi elle parle. « buyer » n'est pas « buy ». */
  function neutre(m, langue) {
    return O.NEUTRES[langue].some(function (x) { return x === m || (Math.abs(x.length - m.length) < 2 && O.racine(x, langue) === O.racine(m, langue)); });
  }
  function racines(t, langue) { return O.decouper(t, langue).map(function (m) { return O.racine(m, langue); }); }

  /** Un sigle absent du document, retrouvé par ses initiales : SMIG dans « salaire minimum interprofessionnel garanti ». */
  function sigle(doc, mot, langue) {
    var mots = doc.mots, n = mot.length;
    for (var i = 0; i < mots.length; i++) {
      if (mots[i][0] !== mot[0]) continue;
      var k = 1, j = i + 1, pris = [mots[i]];
      while (k < n && j < mots.length && j < i + n * 2) {
        if (mots[j][0] === mot[k] && (mots[j].length > 3 || n - k > mots.length - j)) { pris.push(mots[j]); k++; }
        else if (mots[j].length > 3) { if (mots[j][0] === mot[k]) k++; else break; }
        else if (mots[j][0] === mot[k] && mot[k] !== (mots[j + 1] || "")[0]) k++; // « à » dans « société à responsabilité limitée »
        j++;
      }
      if (k === n && pris.length >= Math.min(n, 3) - (n > 3 ? 0 : 1)) return pris.map(function (m) { return O.racine(m, langue); });
    }
    return null;
  }

  function preparer(doc, langue) {
    if (doc.index) return;
    var l = phrases(doc), total = 0;
    doc.df = Object.create(null);
    doc.mots = [];
    doc.index = l.map(function (x) {
      var suite = racines(x.t, langue), s = Object.create(null);
      suite.forEach(function (r) { s[r] = (s[r] || 0) + 1; });
      Object.keys(s).forEach(function (r) { doc.df[r] = (doc.df[r] || 0) + 1; });
      O.normer(x.t).split(" ").forEach(function (m) { if (m) doc.mots.push(m); });
      total += suite.length;
      return { s: s, suite: suite };
    });
    var dernier = null, sous = null;
    l.forEach(function (x, i) {
      if (x.plan !== dernier) { dernier = x.plan; sous = Object.create(null); racines(x.plan.join(" "), langue).forEach(function (r) { sous[r] = 1; }); }
      doc.index[i].plan = sous;
    });
    doc.moyenne = total / Math.max(1, l.length);
  }

  /** Ce que la question attend : « montants », « dates », « delais », ou rien. */
  function genre(question) {
    var q = O.normer(question), a = ATTENDU.filter(function (x) { return x[0].test(q); })[0];
    return a ? a[1] : null;
  }

  /** Les passages qui parlent de la question, le meilleur d'abord (trois au plus). Vide : le document n'en parle pas. */
  function chercher(doc, question, langue) {
    preparer(doc, langue);
    var l = phrases(doc), N = l.length, q = O.normer(question), attendu = genre(question), definir = DEFINIR.test(q);
    var groupes = PROCHES[langue].split("|").map(function (g) { return racines(g, langue); });
    var vus = Object.create(null), mots = O.decouper(question, langue).filter(function (m) {
      var r = O.racine(m, langue), garde = !vus[r] && !VIDES.test(m) && (!neutre(m, langue) || (attendu && DIT_LE_GENRE.test(m))) && (m.length > 1 || /\d/.test(m));
      vus[r] = 1;
      return garde;
    });
    if (SIGNER.test(q)) {
      var bas = l.filter(function (x) { return SIGNATURE.test(O.normer(x.t)); }).pop(); // la dernière : celle du bas de l'acte
      if (bas && mots.length < 4) return [avecSuite(doc, bas, 6)];
    }
    if (!mots.length) return [];
    var demande = mots.map(function (m) {
      var r = O.racine(m, langue), formes = Object.create(null), dit = !!attendu && DIT_LE_GENRE.test(m);
      groupes.forEach(function (g) { if (g.indexOf(r) >= 0) g.forEach(function (x) { formes[x] = 0.7; }); });
      formes[r] = 1;
      var large = null;
      if (!doc.df[r]) {
        if (r.length >= 5) Object.keys(doc.df).some(function (x) { if (x[0] === r[0] && O.presque(r, x)) { formes[x] = 0.9; return true; } return false; }); // faute de frappe
        if (r.length >= 6) Object.keys(doc.df).forEach(function (x) { if (!formes[x] && x.slice(0, 6) === r.slice(0, 6)) formes[x] = 0.75; }); // « construire » et « construction »
        if (!Object.keys(formes).some(function (x) { return doc.df[x]; }) && /^[a-z]{3,6}$/.test(m)) large = sigle(doc, m, langue);
      }
      return { formes: formes, dit: dit, sigle: large };
    });
    var vrais = demande.filter(function (d) { return !d.dit; }).length, faibles = O.decouper(question, langue).filter(function (m) { return neutre(m, langue); }).map(function (m) { return O.racine(m, langue); }).filter(function (r, i, t) { return r.length > 2 && t.indexOf(r) === i && !demande.some(function (d) { return d.formes[r]; }); });
    function vaut(s, d) {
      if (d.sigle) return d.sigle.every(function (r) { return s[r]; }) ? 2 + d.sigle.length * 0.5 : 0;
      var m = 0;
      Object.keys(d.formes).forEach(function (r) { if (s[r]) m = Math.max(m, d.formes[r] * Math.log(1 + N / doc.df[r]) * (s[r] / (s[r] + 0.5))); });
      return m;
    }
    function place(suite, d) { for (var i = 0; i < suite.length; i++) if (d.formes[suite[i]]) return i; return -1; }

    var notes = [];
    l.forEach(function (x, i) {
      var ix = doc.index[i], tete = x.tete !== null && x.tete !== i && x.tete < i ? doc.index[x.tete].s : null, avant = i && l[i - 1].p === x.p && l[i - 1].b === x.b ? doc.index[i - 1].s : null;
      var note = 0, trouves = 0, autour = 0, rare = false, titre = false, genreVu = false, places = [];
      if (attendu) { MOTIFS[attendu].lastIndex = 0; genreVu = MOTIFS[attendu].test(x.t); }
      demande.forEach(function (d) {
        var v = vaut(ix.s, d), w = v ? 0 : Math.max(tete ? vaut(tete, d) * 0.6 : 0, avant ? vaut(avant, d) * 0.4 : 0, vaut(ix.plan, d) * 0.35);
        if (d.dit) { note += (v || w) * 0.6 + (genreVu ? 1 : 0); titre = titre || (genreVu && (v || w) > 0); return; }
        note += v + w;
        if (v) { trouves++; rare = rare || v > Math.log(1 + N / 4) * 0.6; places.push(d.sigle ? 0 : place(ix.suite, d)); } else if (w) autour++;
      });
      if (vrais ? !trouves && !titre && !(autour && genreVu) : !note) return;
      // « jour », « mois », « prendre » sont de toutes les questions : ils ne décident pas, ils départagent.
      faibles.forEach(function (r) { if (ix.s[r]) note += 0.22 * Math.log(1 + N / doc.df[r]); });
      if (vrais) note *= 0.3 + 0.7 * Math.min(1, (trouves + autour * 0.6 + (titre ? 0.7 : 0)) / vrais);
      // Les mots de la question côte à côte (« capital minimum », « marchés de travaux ») disent mieux le sujet que dispersés.
      for (var k = 1; k < places.length; k++) if (places[k] >= 0 && places[k - 1] >= 0 && Math.abs(places[k] - places[k - 1]) <= 2) note *= 1.18;
      if (genreVu) note *= 1.55;
      if (definir && new RegExp("^(?:article[^:.]{0,14}[:.]?[ -]*)?(?:l[ea’']s? ?|une? |on entend par )[^.]{0,60}\\b(?:est|sont|designe|s entend)\\b", "i").test(x.t.normalize("NFD").replace(/[\u0300-\u036f]/g, "")) && places.length && places[0] <= 1) note *= 2.2;
      note /= Math.max(0.72, 0.6 + 0.4 * ix.suite.length / doc.moyenne); // une phrase longue contient plus de mots sans mieux répondre
      if (x.sommaire) note *= 0.25;
      if (/ \| /.test(x.t) && !/\d/.test(x.t)) note *= 0.5; // la ligne de titres d'un tableau
      if (x.t.length < 26 || (x.t.length < 70 && ARTICLE.test(x.t))) note *= 0.7; // un titre seul ne répond pas
      else if (attendu && !genreVu && x.t === x.t.toUpperCase()) note *= 0.5;
      if (!vrais || rare || titre || (trouves + autour * 0.6) / vrais >= 0.3) notes.push({ x: x, note: note });
    });
    notes.sort(function (a, b) { return b.note - a.note || a.x.p - b.x.p; });
    var garde = [];
    notes.some(function (n) {
      if (n.note < notes[0].note * 0.3 || garde.length === 3) return true;
      var ajout = avecSuite(doc, n.x), voisin = garde.filter(function (g) { return g.p === n.x.p && ajout.z >= g.b && ajout.b <= g.z; })[0];
      if (!voisin) garde.push(ajout);
      else if (voisin.z === voisin.b && ajout.z === ajout.b && voisin.b === ajout.b && Math.max(voisin.f, n.x.f) - Math.min(voisin.d, n.x.d) < 340) {
        // Deux phrases du même paragraphe : un seul passage, qui les contient toutes les deux.
        voisin.d = Math.min(voisin.d, n.x.d); voisin.f = Math.max(voisin.f, n.x.f);
        voisin.t = doc.pages[voisin.p][voisin.b].slice(voisin.d, voisin.f);
      }
      return false;
    });
    return garde;
  }
  /** Les mots de la question que le document n'emploie pas, tels que la personne les a écrits (deux au plus, sinon rien). */
  function absents(doc, question, langue) {
    var l = (question.match(/[\p{L}\d][\p{L}\d-]*/gu) || []).filter(function (m, i, t) {
      var n = O.decouper(m, langue)[0], r = n && O.racine(n, langue);
      return n && n.length > 2 && !VIDES.test(n) && !DIT_LE_GENRE.test(n) && !neutre(n, langue) && !doc.df[r] && t.indexOf(m) === i;
    });
    return l.length > 2 ? [] : l;
  }

  /** Un titre ou une case de tableau seuls ne disent rien : ce qui suit vient avec. `z` : dernier paragraphe compris. */
  function avecSuite(doc, x, combien) {
    var blocs = doc.pages[x.p], z = x.b, t = x.t, colonnes = / \| /.test(t) && !/\d/.test(t), annonce = x.titre || combien || x.tete === null ? "" : doc.phrases[x.tete].t;
    if (colonnes) { // les titres d'un tableau : ses lignes viennent avec
      while (z + 1 < blocs.length && z < x.b + 8 && / \| /.test(blocs[z + 1])) { z++; t += " \u00b7 " + blocs[z]; }
      return { p: x.p, b: x.b, z: z, d: 0, f: blocs[x.b].length, t: t, sous: annonce };
    }
    if (!combien && (x.d || x.f < blocs[x.b].length || x.t.length > 70 || /[.!?;]$| \| /.test(x.t))) return { p: x.p, b: x.b, z: z, d: x.d, f: x.f, t: t, sous: annonce };
    while (z + 1 < blocs.length && z < x.b + (combien || 3) && t.length < 150 && !(ARTICLE.test(blocs[z + 1]) && z > x.b)) { z++; t += (/[.:;,!?]$/.test(t) ? " " : " \u00b7 ") + blocs[z]; }
    return { p: x.p, b: x.b, z: z, d: 0, f: blocs[x.b].length, t: t, sous: annonce };
  }

  /** Les sujets que le document annonce lui-même (« Article 6 : Résiliation ») : { nom, p, b }, six au plus, répartis sur tout le document. */
  function sujets(doc) {
    var vus = Object.create(null), l = [];
    phrases(doc).forEach(function (x) {
      var blocs = doc.pages[x.p], suivant = blocs[x.b + 1] || "";
      if (x.sommaire || x.d || x.f < blocs[x.b].length || x.t.length > 64 || suivant.length < 50 || /[.;,:|]$|\.{3}|\|/.test(x.t)) return;
      var nom = x.t.replace(/_/g, "").replace(/^X (?=\p{Lu})/u, "").replace(/^(?:article|art\.?|chapitre|(?:sous-)?section|titre|partie|annexe|clause|chapter|schedule|part)\s+(?:premier|[ivxlc]+\b|\d+)(?:er)?\s*[-–:.)]*\s*/i, "").replace(/^(?:\d{1,2}(?:\.\d{1,2})*|[ivx]{1,4}|[a-z])\s*[-–:.)]+\s*/i, "").trim();
      // Une ligne mal reconnue, un élément de liste, une adresse ou le nom d'un signataire ne sont pas des sujets.
      if (!/^\p{Lu}/u.test(nom) || /@|www|\p{L}\d|\p{Ll}\p{Lu}|\p{Lu}{2}\p{Ll}|^(?:Signature|Fait |Sans |Question)/u.test(nom)) return;
      if (/^(?:\p{Lu}[\p{L}'’-]+ ){1,3}\p{Lu}[\p{L}'’-]+$/u.test(nom) && /\p{Lu}{3}/u.test(nom) && nom !== nom.toUpperCase()) return;
      if (nom === nom.toUpperCase()) nom = nom.toLowerCase();
      nom = nom.charAt(0).toUpperCase() + nom.slice(1);
      var mots = nom.split(" "), lettres = (nom.match(/\p{L}/gu) || []).length, cle = O.normer(nom);
      if (mots.length > 7 || lettres < 4 || lettres < nom.length * 0.75 || !/\p{L}{4}/u.test(nom) || vus[cle] || (x.p === 0 && x.b < 2)) return; // ni le titre du document, ni une ligne mal reconnue
      vus[cle] = 1;
      l.push({ nom: nom, p: x.p, b: x.b });
    });
    if (l.length < 4) return []; // trop peu : des lignes isolées, sans plan
    var pas = Math.max(1, l.length / 6);
    return l.filter(function (_, i) { return Math.floor(i / pas) !== Math.floor((i - 1) / pas); }).slice(0, 6);
  }

  /* ——— Les questions auxquelles ce document répond ———  Celles de l'application (ADR-0148), trouvées ici, sans rien envoyer.
     Leurs règles sont écrites une seule fois, dans core/src/urag_core/premieres_questions.py ; tools/site/premieres.py les recopie. */
  /* règles:début */
  var REGLES = {"noms":{"{duree}":"(?:\\b(?:\\d{1,4}|une?|deux|trois|quatre|cinq|six|sept|huit|neuf|dix|onze|douze|treize|quatorze|quinze|seize|vingt(?:[- ](?:et[- ])?[a-z]+)?|trente|quarante(?:[- ]cinq)?|cinquante|soixante(?:[- ][a-z]+)?|quatre[- ]vingts?(?:[- ][a-z]+)?|cent(?:[- ][a-z]+)?)\\s?(?:\\(\\s?\\d{1,4}\\s?\\)\\s?)?(?:heures?|jours?|semaines?|mois|ans?|annees?)\\b)","{montant}":"(?:(?<![\\d.,])\\d[\\d\\s.,]{0,24}\\)?\\s?(?:millions?\\s(?:de\\s)?|milliards?\\s(?:de\\s)?)?(?:F\\s?\\.?\\s?CFA|FCFA|XOF|francs?|euros?|€|dollars?|\\$))","{date}":"(?:\\b\\d{1,2}(?:er)? (?:janvier|fevrier|mars|avril|mai|juin|juillet|aout|septembre|octobre|novembre|decembre) \\d{4}|\\b\\d{1,2}[/.]\\d{1,2}[/.]\\d{4})","{taux}":"(?:\\b\\d{1,3}(?:[.,]\\d{1,3})?\\s?(?:%|pour cent))","{heure}":"(?:\\b\\d{1,2}\\s?(?:h\\b|heures?\\b))"},"sortes":[["\\bbail\\b|\\bcontrat de location\\b","du bail","le bail","il","ce bail"],["\\bconvention\\b","de la convention","la convention","elle","cette convention"],["\\barrete\\b","de l'arrêté","l'arrêté","il","cet arrêté"],["\\bdecret\\b","du décret","le décret","il","ce décret"],["\\bloi\\b","de la loi","la loi","elle","cette loi"],["\\breglement\\b","du règlement","le règlement","il","ce règlement"],["\\baccord\\b","de l'accord","l'accord","il","cet accord"],["\\bmandat\\b","du mandat","le mandat","il","ce mandat"],["\\bcontrat\\b","du contrat","le contrat","il","ce contrat"],["\\brapport\\b","du rapport","le rapport","il","ce rapport"],["\\bproces-verbal\\b|\\bPV\\b","du procès-verbal","le procès-verbal","il","ce procès-verbal"],["\\bbordereau\\b","du bordereau","le bordereau","il","ce bordereau"],["\\bnote\\b","de la note","la note","elle","cette note"],["\\bprocedure\\b","de la procédure","la procédure","elle","cette procédure"],["\\bcharte\\b","de la charte","la charte","elle","cette charte"]],"autre":["du document","ce document","il","ce texte"],"disent":["ce document","le rapport","le procès-verbal","le bordereau","la note"],"regles":[["montant","loyer","Quel est le loyer mensuel ?",["\\b(?:loyer mensuel)\\b","\\b(?:loyer mensuel)\\b(?:(?!\\b(?:penalite|amende|caution|garantie|major|indemnite|retenue|provision|arriere|impot|taxe|frais|honoraire|prime|acompte|avance|remise|rabais|reduction|dette|interet|charges|retard|loyer|salaire|prix|budget|mensualite|depense|augment|rendue?|restitu|rembours))[^|]){0,110}?{montant}|{montant} (?:de |du |d['']|au titre du |pour la |pour le )(?:loyer mensuel)\\b"],1,""],["montant","loyer","Quel est le loyer annuel ?",["\\b(?:loyer annuel)\\b","\\b(?:loyer annuel)\\b(?:(?!\\b(?:penalite|amende|caution|garantie|major|indemnite|retenue|provision|arriere|impot|taxe|frais|honoraire|prime|acompte|avance|remise|rabais|reduction|dette|interet|charges|retard|loyer|salaire|prix|budget|mensualite|depense|augment|rendue?|restitu|rembours))[^|]){0,110}?{montant}|{montant} (?:de |du |d['']|au titre du |pour la |pour le )(?:loyer annuel)\\b"],1,""],["montant","loyer","Quel est le loyer ?",["\\b(?:(?<!mois de )(?<!retard de )loyer)\\b","\\b(?:(?<!mois de )(?<!retard de )loyer)\\b(?:(?!\\b(?:penalite|amende|caution|garantie|major|indemnite|retenue|provision|arriere|impot|taxe|frais|honoraire|prime|acompte|avance|remise|rabais|reduction|dette|interet|charges|retard|loyer|salaire|prix|budget|mensualite|depense|augment|rendue?|restitu|rembours))[^|]){0,110}?{montant}|{montant} (?:de |du |d['']|au titre du |pour la |pour le )(?:(?<!mois de )(?<!retard de )loyer)\\b"],1,""],["montant","","Combien coûte la scolarité ?",["\\b(?:scolarite)\\b","\\b(?:scolarite)\\b(?:(?!\\b(?:penalite|amende|caution|garantie|major|indemnite|retenue|provision|arriere|impot|taxe|frais|honoraire|prime|acompte|avance|remise|rabais|reduction|dette|interet|charges|retard|loyer|salaire|prix|budget|mensualite|depense|augment|rendue?|restitu|rembours))[^|]){0,110}?{montant}|{montant} (?:de |du |d['']|au titre du |pour la |pour le )(?:scolarite)\\b"],1,""],["montant","paie","Quel est le salaire minimum ?",["\\b(?:salaire minimum[^|.]{0,40}|SMIG)\\b","\\b(?:salaire minimum[^|.]{0,40}|SMIG)\\b(?:(?!\\b(?:penalite|amende|caution|garantie|major|indemnite|retenue|provision|arriere|impot|taxe|frais|honoraire|prime|acompte|avance|remise|rabais|reduction|dette|interet|charges|retard|loyer|salaire|prix|budget|mensualite|depense|augment|rendue?|restitu|rembours))[^|]){0,110}?{montant}|{montant} (?:de |du |d['']|au titre du |pour la |pour le )(?:salaire minimum[^|.]{0,40}|SMIG)\\b"],1,""],["montant","paie","Quel est le salaire prévu ?",["\\b(?:(?<!sur )(?<!sur le )salaire|remuneration)\\b","\\b(?:(?<!sur )(?<!sur le )salaire|remuneration)\\b(?:(?!\\b(?:penalite|amende|caution|garantie|major|indemnite|retenue|provision|arriere|impot|taxe|frais|honoraire|prime|acompte|avance|remise|rabais|reduction|dette|interet|charges|retard|loyer|salaire|prix|budget|mensualite|depense|augment|rendue?|restitu|rembours))[^|]){0,110}?{montant}|{montant} (?:de |du |d['']|au titre du |pour la |pour le )(?:(?<!sur )(?<!sur le )salaire|remuneration)\\b"],0,"\\b(?:contrat|convention|credit|pret|bail|marche|accord|engagement|offre)\\b"],["personne","décision","Qui a obtenu le marché ?",["\\battribue le marche a|\\bmarche est attribue a|\\battributaire\\s?:|\\battributaire (?:\\w+ ){0,2}est (?:la societe|l['']entreprise|le groupement|le cabinet|M\\.|Mme)"],1,""],["montant","","Quel est le montant du prêt ?",["\\b(?:prete|pret de|credit de) {montant}"],0,""],["montant","","Quel est le budget ?",["\\b(?:budget)\\b","\\b(?:budget)\\b(?:(?!\\b(?:penalite|amende|caution|garantie|major|indemnite|retenue|provision|arriere|impot|taxe|frais|honoraire|prime|acompte|avance|remise|rabais|reduction|dette|interet|charges|retard|loyer|salaire|prix|budget|mensualite|depense|augment|rendue?|restitu|rembours))[^|]){0,110}?{montant}|{montant} (?:de |du |d['']|au titre du |pour la |pour le )(?:budget)\\b"],1,""],["montant","prix","Quel est le prix de vente ?",["\\b(?:prix de vente)\\b","\\b(?:prix de vente)\\b(?:(?!\\b(?:penalite|amende|caution|garantie|major|indemnite|retenue|provision|arriere|impot|taxe|frais|honoraire|prime|acompte|avance|remise|rabais|reduction|dette|interet|charges|retard|loyer|salaire|prix|budget|mensualite|depense|augment|rendue?|restitu|rembours))[^|]){0,110}?{montant}|{montant} (?:de |du |d['']|au titre du |pour la |pour le )(?:prix de vente)\\b"],0,""],["montant","","Quelle redevance faut-il payer ?",["\\b(?:redevance)\\b","\\b(?:redevance)\\b(?:(?!\\b(?:penalite|amende|caution|garantie|major|indemnite|retenue|provision|arriere|impot|taxe|frais|honoraire|prime|acompte|avance|remise|rabais|reduction|dette|interet|charges|retard|loyer|salaire|prix|budget|mensualite|depense|augment|rendue?|restitu|rembours))[^|]){0,110}?{montant}|{montant} (?:de |du |d['']|au titre du |pour la |pour le )(?:redevance)\\b"],0,""],["montant","prix","Quel est le total à payer ?",["\\b(?:total (?:TTC|a payer|general)|net a payer|montant total(?= ?:| est| a payer| TTC))\\b","\\b(?:total (?:TTC|a payer|general)|net a payer|montant total(?= ?:| est| a payer| TTC))\\b(?:(?!\\b(?:penalite|amende|caution|garantie|major|indemnite|retenue|provision|arriere|impot|taxe|frais|honoraire|prime|acompte|avance|remise|rabais|reduction|dette|interet|charges|retard|loyer|salaire|prix|budget|mensualite|depense|augment|rendue?|restitu|rembours))[^|]){0,110}?{montant}|{montant} (?:de |du |d['']|au titre du |pour la |pour le )(?:total (?:TTC|a payer|general)|net a payer|montant total(?= ?:| est| a payer| TTC))\\b"],0,""],["montant","prix","Quel est le prix ?",["\\b(?:prix|forfait|tarif)\\b","\\b(?:prix|forfait|tarif)\\b(?:(?!\\b(?:penalite|amende|caution|garantie|major|indemnite|retenue|provision|arriere|impot|taxe|frais|honoraire|prime|acompte|avance|remise|rabais|reduction|dette|interet|charges|retard|loyer|salaire|prix|budget|mensualite|depense|augment|rendue?|restitu|rembours))[^|]){0,110}?{montant}|{montant} (?:de |du |d['']|au titre du |pour la |pour le )(?:prix|forfait|tarif)\\b"],0,""],["montant","","Quel est le dépôt de garantie ?",["\\b(?:depot de garantie)\\b","\\b(?:depot de garantie)\\b(?:(?!\\b(?:penalite|amende|caution|garantie|major|indemnite|retenue|provision|arriere|impot|taxe|frais|honoraire|prime|acompte|avance|remise|rabais|reduction|dette|interet|charges|retard|loyer|salaire|prix|budget|mensualite|depense|augment|rendue?|restitu|rembours))[^|]){0,110}?(?:{montant}|{duree} de loyer)|(?:{montant}|{duree} de loyer) (?:de |du |d['']|au titre du |pour la |pour le )(?:depot de garantie)\\b"],0,""],["montant","","À combien s'élève la caution ?",["\\b(?:caution)\\b","\\b(?:caution)\\b(?:(?!\\b(?:penalite|amende|caution|garantie|major|indemnite|retenue|provision|arriere|impot|taxe|frais|honoraire|prime|acompte|avance|remise|rabais|reduction|dette|interet|charges|retard|loyer|salaire|prix|budget|mensualite|depense|augment|rendue?|restitu|rembours))[^|]){0,110}?(?:{montant}|{duree} de loyer)|(?:{montant}|{duree} de loyer) (?:de |du |d['']|au titre du |pour la |pour le )(?:caution)\\b"],0,""],["montant","","Quel est le montant de la prime ?",["\\b(?:prime)\\b","\\b(?:prime)\\b(?:(?!\\b(?:penalite|amende|caution|garantie|major|indemnite|retenue|provision|arriere|impot|taxe|frais|honoraire|prime|acompte|avance|remise|rabais|reduction|dette|interet|charges|retard|loyer|salaire|prix|budget|mensualite|depense|augment|rendue?|restitu|rembours))[^|]){0,110}?{montant}|{montant} (?:de |du |d['']|au titre du |pour la |pour le )(?:prime)\\b"],0,""],["montant","","Quel est le montant de l'acompte ?",["\\b(?:acompte)\\b","\\b(?:acompte)\\b(?:(?!\\b(?:penalite|amende|caution|garantie|major|indemnite|retenue|provision|arriere|impot|taxe|frais|honoraire|prime|acompte|avance|remise|rabais|reduction|dette|interet|charges|retard|loyer|salaire|prix|budget|mensualite|depense|augment|rendue?|restitu|rembours))[^|]){0,110}?{montant}|{montant} (?:de |du |d['']|au titre du |pour la |pour le )(?:acompte)\\b"],0,""],["montant","prix","Combien cela coûte-t-il ?",["\\b(?:coute(?:nt)?)\\b","\\b(?:coute(?:nt)?)\\b(?:(?!\\b(?:penalite|amende|caution|garantie|major|indemnite|retenue|provision|arriere|impot|taxe|frais|honoraire|prime|acompte|avance|remise|rabais|reduction|dette|interet|charges|retard|loyer|salaire|prix|budget|mensualite|depense|augment|rendue?|restitu|rembours))[^|]){0,110}?{montant}|{montant} (?:de |du |d['']|au titre du |pour la |pour le )(?:coute(?:nt)?)\\b"],0,""],["montant","","Quel est le montant du financement ?",["\\b(?:finance|subvention|financement)\\b","\\b(?:finance|subvention|financement)\\b(?:(?!\\b(?:penalite|amende|caution|garantie|major|indemnite|retenue|provision|arriere|impot|taxe|frais|honoraire|prime|acompte|avance|remise|rabais|reduction|dette|interet|charges|retard|loyer|salaire|prix|budget|mensualite|depense|augment|rendue?|restitu|rembours))[^|]){0,110}?{montant}|{montant} (?:de |du |d['']|au titre du |pour la |pour le )(?:finance|subvention|financement)\\b"],0,""],["montant","","Quel est le capital social ?",["\\b(?:capital(?: social)?)\\b","\\b(?:capital(?: social)?)\\b(?:(?!\\b(?:penalite|amende|caution|garantie|major|indemnite|retenue|provision|arriere|impot|taxe|frais|honoraire|prime|acompte|avance|remise|rabais|reduction|dette|interet|charges|retard|loyer|salaire|prix|budget|mensualite|depense|augment|rendue?|restitu|rembours))[^|]){0,110}?{montant}|{montant} (?:de |du |d['']|au titre du |pour la |pour le )(?:capital(?: social)?)\\b","^(?!.*\\b(?:reduction|augment))"],0,""],["durée","durée","Quelle est la durée {du thing} ?",["\\b(?:pour|duree)\\b","\\b(?<thing>bail|contrat|convention|mandat|accord|pret|engagement)\\b.{0,60}?\\b(?:(?:conclue?|consentie?|signee?|passee?|accordee?)\\b.{0,25}?\\bpour|duree)\\b.{0,40}?{duree}"],0,""],["durée","durée","Quelle est la durée {du thing} ?",["\\bduree d","\\bduree (?:du |de la |de l['']\\s?)(?<thing>bail|contrat|convention|mandat|accord|pret|engagement)\\b.{0,40}?{duree}"],0,""],["date","fin","Quand {le thing} prend-{il thing} fin ?",["(?:expire|prend fin|prendra fin|se termine|arrive a (?:echeance|expiration|terme))","\\b(?:le|la|l[''])\\s?(?<thing>projet|chantier|mandat|stage|marche|bail|contrat|accord|pret|abonnement|essai|concours|convention|licence|garantie|periode d'essai|formation|campagne|mission|inscription)\\b.{0,60}?\\b(?:expire|prend fin|prendra fin|se termine|arrive a (?:echeance|expiration|terme))\\b.{0,40}?{date}"],0,""],["durée","préavis","Quel est le préavis ?",["\\bpreavis\\b","\\bpreavis\\b(?:(?!\\bfin\\b)[^,|]){0,45}?{duree}|{duree} (?:de |d[''])preavis\\b","\\b(?:demission|licenci|quitt|depart|agent|salarie|employe|employeur|travailleur|locataire|preneur|bailleur)","^(?!.*\\b(?:indemnite))"],1,""],["durée","préavis","Quel est le préavis ?",["\\bpreavis\\b","\\bpreavis\\b(?:(?!\\bfin\\b)[^,|]){0,45}?{duree}|{duree} (?:de |d[''])preavis\\b","^(?!.*\\b(?:indemnite))"],0,""],["durée","","Combien de temps dure la période d'essai ?",["\\b(?:periode d['']essai)\\b","\\b(?:periode d['']essai)\\b(?:(?!\\b(?:penalite|amende|caution|garantie|major|indemnite|retenue|provision|arriere|impot|taxe|frais|honoraire|prime|acompte|avance|remise|rabais|reduction|dette|interet|charges|retard|loyer|salaire|prix|budget|mensualite|depense|augment|rendue?|restitu|rembours))[^|]){0,110}?{duree}|{duree} (?:de |du |d['']|au titre du |pour la |pour le )(?:periode d['']essai)\\b"],0,""],["durée","","À combien de jours de congé a-t-on droit ?",["\\bconges?\\b","\\b(?:\\d{1,3}|une?|deux|trois|quatre|cinq|six|sept|huit|neuf|dix|onze|douze|treize|quatorze|quinze|seize|vingt(?:[- ](?:et[- ])?[a-z]+)?|trente|quarante(?:[- ]cinq)?|cinquante|soixante(?:[- ][a-z]+)?|quatre[- ]vingts?(?:[- ][a-z]+)?|cent(?:[- ][a-z]+)?)\\s?(?:\\(\\s?\\d{1,3}\\s?\\)\\s?)?jours?\\b(?: ouvrables?| ouvres?| calendaires?)? (?:de |d[''])conges?\\b|\\bconges? (?:annuels?|payes?)\\b[^,|]{0,40}?\\b(?:\\d{1,3}|une?|deux|trois|quatre|cinq|six|sept|huit|neuf|dix|onze|douze|treize|quatorze|quinze|seize|vingt(?:[- ](?:et[- ])?[a-z]+)?|trente|quarante(?:[- ]cinq)?|cinquante|soixante(?:[- ][a-z]+)?|quatre[- ]vingts?(?:[- ][a-z]+)?|cent(?:[- ][a-z]+)?)\\s?(?:\\(\\s?\\d{1,3}\\s?\\)\\s?)?jours?\\b","\\b(?:par an|par mois|par annee|annuels?)\\b","^(?!.*\\b(?:supplementaires?|en plus|exceptionnel|maternite|paternite|maladie))"],1,""],["durée","","Combien de jours de télétravail par semaine ?",["\\bteletravail","\\bjours? par semaine\\b"],1,""],["date","limite","Quelle est la date limite ?",["\\bdate limite\\b","{date}"],1,""],["personne","","Quelles pièces faut-il fournir ?",["\\bpieces? (?:a fournir|a joindre|(?:justificatives )?suivantes)\\b|\\bpresente une piece d.identite|\\bdossier (?:de \\w+ )?(?:comprend|est compose)\\b"],0,""],["date","","Quand {ce} entre-t-{il} en vigueur ?",["\\ben vigueur\\b|\\bs.applique\\b|\\bapplicable\\b","\\bentre(?:ra)? en vigueur\\b.{0,25}?\\b(?:le|du|au) {date}|\\b(?:s.applique|applicable) a (?:partir|compter) du {date}|\\ba (?:compter|partir) du {date}.{0,90}?\\b(?:entre(?:ra)? en vigueur|s.applique|est applicable)\\b"],1,""],["date","remise","Quand les {thing} seront-{ils done} {done} ?",["\\bseront\\b","\\bles (?<thing>[a-za-ÿ-]{3,20}) seront (?<done>(?:remis|distribue|publie|verse|paye|affiche|communique|livre)(?:es|e|s)?)\\b.{0,60}?{date}"],0,""],["date","remise","Quand {the} {thing} sera-t-{elle the} {done} ?",["\\bsera\\b","\\b(?<the>le|la) (?<thing>[a-za-ÿ-]{3,20}) sera (?<done>(?:remis|distribue|publie|verse|paye|affiche|communique|livre)e?)\\b.{0,60}?{date}"],0,""],["date","réunion","Quand a lieu {le event} ?",["\\blieu\\b|\\bse tiendra\\b|\\best ","\\b(?:la |le |l['']\\s?)(?<event>reunion|assemblee generale|assemblee|seance|rentree|ceremonie|formation|audience|soutenance|rencontre|inauguration|atelier|seminaire|concours|examen)\\b.{0,50}?\\b(?:aura lieu|se tiendra|est (?:fixee?|convoquee?|prevue?))\\b.{0,40}?{date}"],0,""],["date","","Quand a lieu la prochaine {visit} ?",["\\bprochaine\\b","\\bprochaine (?<visit>visite|revision|inspection|reunion|seance|assemblee|audience|livraison)\\b.{0,60}?{date}"],0,""],["montant","","Quelle pénalité est prévue ?",["\\b(?:penalites?|majoration)\\b","\\b(?:penalites?|majoration)\\b(?:(?!\\b(?:penalite|amende|caution|garantie|major|indemnite|retenue|provision|arriere|impot|taxe|frais|honoraire|prime|acompte|avance|remise|rabais|reduction|dette|interet|charges|retard|loyer|salaire|prix|budget|mensualite|depense|augment|rendue?|restitu|rembours))[^|]){0,110}?(?:{montant}|{taux})|(?:{montant}|{taux}) (?:de |du |d['']|au titre du |pour la |pour le )(?:penalites?|majoration)\\b"],0,""],["montant","taux","Quel est le taux d'intérêt ?",["\\b(?:taux (?:\\w+ ){0,2}(?:d['']|des |de l[''])interets?)\\b","\\b(?:taux (?:\\w+ ){0,2}(?:d['']|des |de l[''])interets?)\\b(?:(?!\\b(?:penalite|amende|caution|garantie|major|indemnite|retenue|provision|arriere|impot|taxe|frais|honoraire|prime|acompte|avance|remise|rabais|reduction|dette|interet|charges|retard|loyer|salaire|prix|budget|mensualite|depense|augment|rendue?|restitu|rembours))[^|]){0,110}?{taux}|{taux} (?:de |du |d['']|au titre du |pour la |pour le )(?:taux (?:\\w+ ){0,2}(?:d['']|des |de l[''])interets?)\\b"],0,""],["montant","taux","Quel est le taux ?",["\\b(?:taux(?: annuel| mensuel| fixe| unique)?)\\b","\\b(?:taux(?: annuel| mensuel| fixe| unique)?)\\b(?:(?!\\b(?:penalite|amende|caution|garantie|major|indemnite|retenue|provision|arriere|impot|taxe|frais|honoraire|prime|acompte|avance|remise|rabais|reduction|dette|interet|charges|retard|loyer|salaire|prix|budget|mensualite|depense|augment|rendue?|restitu|rembours))[^|]){0,110}?{taux}|{taux} (?:de |du |d['']|au titre du |pour la |pour le )(?:taux(?: annuel| mensuel| fixe| unique)?)\\b","^(?!.*\\b(?:retard|inferieur|superieur|depass|exced|au moins|incapacite|horaire))"],0,""],["montant","","Quelle amende est prévue ?",["\\b(?:amende)\\b","\\b(?:amende)\\b(?:(?!\\b(?:penalite|amende|caution|garantie|major|indemnite|retenue|provision|arriere|impot|taxe|frais|honoraire|prime|acompte|avance|remise|rabais|reduction|dette|interet|charges|retard|loyer|salaire|prix|budget|mensualite|depense|augment|rendue?|restitu|rembours))[^|]){0,110}?{montant}|{montant} (?:de |du |d['']|au titre du |pour la |pour le )(?:amende)\\b"],0,""],["règle","décision","Qu'a décidé {body} ?",["\\b(?<body>(?:le conseil(?: (?:communal|municipal|regional|d['']administration|de discipline|de classe))?|la commission|le comite|l['']assemblee(?: generale)?))(?![\\w'']).{0,40}?\\b(?:decide|adopte|approuve|attribue|accorde|autorise|rejette|valide|fixe)\\b"],0,"proces-verbal|\\bPV\\b|deliberation|compte[- ]rendu|\\bdecision\\b"],["personne","","Quel service a versé ces documents ?",["\\bservice (?:versant|producteur)\\s?:"],0,""],["date","","Quelles sont les dates extrêmes ?",["\\bdates extremes\\b"],0,""],["personne","","Qui était présent ?",["^(?:.{0,46} — )?etaient presents\\b|\\bpresents\\s?:"],0,"proces-verbal|\\bPV\\b|deliberation|compte[- ]rendu|\\bdecision\\b"],["règle","","Quelle température faut-il respecter ?",["\\btemperature\\b","\\d+\\s?°"],0,""],["règle","","Quelle garantie est demandée ?",["\\ben garantie\\b|\\ben gage\\b|\\bhypotheque\\b|\\bnantissement\\b"],0,"\\b(?:contrat|convention|credit|pret|bail|marche|accord|engagement|offre)\\b|proces-verbal|\\bPV\\b|deliberation|compte[- ]rendu|\\bdecision\\b"],["personne","","Qui faut-il appeler ?",["\\bappel(?:le|er|ez) (?:le\\s|la\\s|l['']\\s?|les\\s)(?:technicien|gardien|medecin|pompiers|police|secours|responsable|standard|service|SAMU|directeur|directrice|surveillant|pharmacien|infirmi|electricien|plombier|numero|prestataire)"],0,""],["règle","","Que manque-t-il ?",["\\bil manque\\b"],0,""],["règle","","Quelles sont les recommandations ?",["\\bnous recommandons\\b|\\brecommandations?\\s?(?::|—)"],0,""],["règle","","Quels sont les objectifs ?",["^objectifs?(?: \\w+){0,3} —|\\bobjectifs?\\s?:|\\ba pour objectifs?\\b|\\b(?:(?<!dont )l['']objectif|(?<!dont )les objectifs) (?:\\w+ ){0,3}(?:est|sont)\\b"],0,""],["règle","","Que demande cette lettre ?",["\\bje sollicite\\b|\\b(?:nous vous prions|je vous prie) (?!d.agreer|de croire|de recevoir|de trouver|d.accepter|d.excuser)|\\b(?:nous vous demandons|je vous demande)\\b|\\bl.honneur de (?:solliciter|(?:vous )?demander|vous prier)\\b"],0,"\\b(?:lettre|courrier|objet ?:|monsieur|madame|messieurs)"],["règle","cas","Que faire en cas {d case} ?",["\\ben cas (?:de |d['']\\s?)(?<case>retard|litige|desaccord|maladie|accident|absence|panne|coupure de courant|vol|perte|deces|incendie|resiliation|rupture|demission|grossesse|sinistre|faute grave|empechement|force majeure|urgence|non-paiement|defaut de paiement|inondation|fuite|malaise|blessure|doute|erreur|refus)s?\\b","\\b(?!avez|pouvez|serez|aurez|chez|assez)[a-z]{3,}ez\\b|\\bil faut\\b"],0,""],["règle","cas","Que se passe-t-il en cas {d case} ?",["\\ben cas (?:de |d['']\\s?)(?<case>retard|litige|desaccord|maladie|accident|absence|panne|coupure de courant|vol|perte|deces|incendie|resiliation|rupture|demission|grossesse|sinistre|faute grave|empechement|force majeure|urgence|non-paiement|defaut de paiement|inondation|fuite|malaise|blessure|doute|erreur|refus)s?\\b"],0,""],["règle","cas","Que se passe-t-il en cas d'absence ?",["\\babsences? (?:injustifiees?|non justifiees?|sans motif)\\b"],0,""],["règle","cas","Que se passe-t-il en cas de retard ?",["\\bretards? non justifies?\\b|\\btout retard\\b"],0,""],["date","","Quels sont les horaires ?",["\\b(?:ouverte?s?|ouvre|ferme|horaires?)\\b","{heure}","^(?!.*\\b(?:seance|reunion|assemblee|audience|offres|plis|soumissions|debats|ceremonie))"],0,""],["durée","","En combien de temps se fait l'intervention ?",["\\binterv","\\bintervention\\b.{0,60}?{duree}|\\b(?:prestataire|technicien|fournisseur|equipe|entreprise|societe|reparateur)\\b.{0,40}?\\bintervien(?:t|nent|dra|dront)\\b.{0,40}?{duree}"],0,"\\b(?:contrat|convention|credit|pret|bail|marche|accord|engagement|offre)\\b"],["durée","","Combien de temps à l'avance faut-il faire la demande ?",["\\bdemandes?\\b(?! d.avis)","\\bau moins {duree} avant\\b"],0,""],["durée","","Combien de temps {ce thing} est-{il thing} valable ?",["\\bvalable\\b","\\b(?<thing>offre|devis|proposition)\\b.{0,30}?\\bvalable\\b.{0,25}?{duree}"],0,""],["durée","délai","Quel est le délai {what} ?",["\\bdelai d","\\bdelai (?<what>(?:de |d['']\\s?)(?:paiement|reglement|livraison|recours|appel|opposition|traitement|reponse|execution|retractation|reclamation|remboursement|depot|instruction|realisation|intervention|prescription|conservation|convocation))\\b.{0,60}?{duree}"],0,""],["durée","délai","Quel est le délai {what} ?",["\\bdu delai d","{duree} du delai (?<what>(?:de |d['']\\s?)(?:paiement|reglement|livraison|recours|appel|opposition|traitement|reponse|execution|retractation|reclamation|remboursement|depot|instruction|realisation|intervention|prescription|conservation|convocation))\\b"],0,""],["durée","délai","Quel est le délai ?",["\\bdelai\\b","\\bdelai(?: (?:est|sera|maximum|maximal|prevu|fixe)\\b| ?:).{0,40}?{duree}"],0,""],["lieu","","Où se trouve le siège ?",["\\bsiege(?: social)?\\b.{0,40}?\\best (?:fixe |situe |etabli |sis )?(?:a|au)\\b|\\bsiege(?: social)?(?: ?: ?\\w|,? (?:sis|situe) (?:a|au)\\b)"],0,""],["règle","","Qu'est-ce qui est obligatoire ?",["\\best obligatoire\\b|\\bsont obligatoires\\b"],0,""],["règle","","Qu'est-ce qui est interdit ?",["\\b(?:est|sont) (?:strictement |formellement )?interdite?s?\\b"],0,""],["règle","objet","Quel est l'objet {du what} ?",["\\bpresente? (?<what>contrat|convention|accord|arrete|decret|loi|reglement|marche|bail|charte|procedure|association|societe|cooperative|fondation|groupement|projet|mission|acte uniforme)\\b.{0,40}?\\ba pour objet\\b"],1,""],["règle","objet","Quel est l'objet {du what} ?",["\\b(?<what>contrat|convention|accord|arrete|decret|loi|reglement|marche|bail|charte|procedure|association|societe|cooperative|fondation|groupement|projet|mission|acte uniforme)\\b.{0,40}?\\ba pour objet\\b"],0,""],["date","limite","Quelle date limite faut-il respecter ?",["\\b(?:avant|tard|jusqu.au)\\b","\\b(?:avant le|au plus tard le) {date}|\\b(?:recue?s?|acceptee?s?|ouvertes?|deposee?s?|inscriptions?|candidatures?|dossiers?)\\b.{0,60}?\\bjusqu.au {date}","^(?!.*\\b(?:embauch|recrut|nee?s?\\b|conclu|signe|construi|entree?s?\\b|acquis|delivr|etabli|nomme))"],0,""],["date","","De quand date ce document ?",["\\d{4}","^(?:ainsi )?(?:fait|signee?)\\b.{0,60}?\\ble (?:\\w+di )?{date}|^(?:le |la |l[''])presente? .{0,40}?\\b(?:signee?|conclue?|etablie?)\\b.{0,60}?\\ble (?:\\w+di )?{date}|^[a-za-ÿ][a-za-ÿ' -]{2,30}, \\ble (?:\\w+di )?{date}\\.?$"],0,""]],"tableaux":[["durée","Combien de temps faut-il garder ces documents ?",["\\bDUA\\b|\\bduree\\b","\\bsort final\\b"]],["règle","Où sont rangés ces dossiers ?",["\\bcote\\b","\\b(?:emplacement|magasin|travee)\\b"]],["montant","Combien a été dépensé ?",["\\bdepense|\\brealise|\\bdepenses?\\b"]],["montant","Combien coûte la scolarité ?",["\\bscolarite\\b"]],["montant","Quels sont les prix ?",["\\b(?:prix|tarifs?)\\b"]]],"titre":"^(?:(?:article|art\\.?|section|chapitre|titre|partie|point) (?:[\\dIVXLC]{1,5}(?:er|re|e)?|premier|premiere)\\s?[.:)–—-]{0,2}\\s?|\\d{1,2}(?:\\.\\d{1,2}){0,3}\\s?[.)–—-]\\s?)(?<name>[a-z][^\\n.,;:!?|]{2,44}[a-z])$","ordinaire":"^(?:objet\\b.*|preambule|introduction|conclusion|sommaire|table des matieres|annexes?\\b.*|decision|signatures?|definitions?|dispositions?\\b.*|autres?\\b.*|generalites|vu\\b.*|entre les soussignes|considerant\\b.*|page\\b.*|date\\b.*|nom\\b.*)$","loin":"loyer|scolarite|salaire minimum|SMIG|le marche a|attributaire|est attribue|budget|conge|preavis|teletravail|date limite|en vigueur|applique a|applicable a|a pour objet|\\bfait .{2,40} le \\d","feminins":["assemblée","assemblée générale","association","audience","campagne","charte","convention","coopérative","cérémonie","fondation","formation","garantie","inauguration","inscription","licence","loi","mission","offre","procédure","proposition","période d'essai","rencontre","rentrée","réunion","société","soutenance","séance"],"accents":{"desaccord":"désaccord","deces":"décès","resiliation":"résiliation","demission":"démission","empechement":"empêchement","defaut de paiement":"défaut de paiement","marche":"marché","pret":"prêt","periode d'essai":"période d'essai","reunion":"réunion","assemblee generale":"assemblée générale","assemblee":"assemblée","seance":"séance","rentree":"rentrée","ceremonie":"cérémonie","seminaire":"séminaire","arrete":"arrêté","decret":"décret","reglement":"règlement","procedure":"procédure","societe":"société","cooperative":"coopérative","distribue":"distribué","distribuee":"distribuée","distribues":"distribués","distribuees":"distribuées","publie":"publié","publiee":"publiée","publies":"publiés","publiees":"publiées","verse":"versé","versee":"versée","verses":"versés","versees":"versées","paye":"payé","payee":"payée","payes":"payés","payees":"payées","affiche":"affiché","affichee":"affichée","affiches":"affichés","affichees":"affichées","communique":"communiqué","communiquee":"communiquée","communiques":"communiqués","communiquees":"communiquées","livre":"livré","livree":"livrée","livres":"livrés","livrees":"livrées","revision":"révision","l'assemblee":"l'assemblée","l'assemblee generale":"l'assemblée générale","le conseil regional":"le conseil régional"}};
  /* règles:fin */
  var COURT = 20000, ASSEZ = 50000; // signes : 24 et 60 passages de l'application ; au-delà, seules les règles précises, et où elles s'appliquent
  /** Sans accents, signe pour signe : un titre en capitales et un scan les perdent souvent. */
  function plat(t) { return t.replace(/[à-üÀ-Ü]/g, function (c) { return c.normalize("NFD")[0]; }).replace(/[œŒæÆ]/g, "w").replace(/’/g, "'"); }
  /** Une règle de l'application, préparée à son premier emploi : toutes à la fois, un petit téléphone y passerait une seconde.
      « d » donne la place des mots relevés, pour les reprendre avec leurs accents. */
  function regle(liste, k) {
    var m = liste[k];
    if (typeof m === "string" && m) m = liste[k] = new RegExp(m.replace(/\{[a-z]{4,}\}/g, function (n) { return REGLES.noms[n]; }), /\(\?<[a-z]/.test(m) ? "id" : "i");
    return m;
  }
  /** Un mot relevé avec son article, ou le pronom qui le reprend : « du bail », « cette offre », « elles ». */
  function forme(f, mot) {
    var elle = REGLES.feminins.indexOf(mot) >= 0, voyelle = /^[aeéiou]/.test(mot);
    return { le: (voyelle ? "l'" : elle ? "la " : "le ") + mot, du: (voyelle ? "de l'" : elle ? "de la " : "du ") + mot, d: (voyelle ? "d'" : "de ") + mot, ce: (elle ? "cette " : voyelle ? "cet " : "ce ") + mot, il: elle ? "elle" : "il", ils: /es$/.test(mot) ? "elles" : "ils", elle: mot === "la" ? "elle" : "il" }[f];
  }
  /** Les mots que la règle relève dans la phrase ; rien si l'un de ses motifs n'y est pas. */
  function relever1(motifs, dit, lu) {
    var mots = {};
    return motifs.every(function (_, k) {
      var t = regle(motifs, k).exec(lu), ou = t && t.indices && t.indices.groups;
      Object.keys(ou || {}).forEach(function (g) { var mot = ou[g] ? dit.slice(ou[g][0], ou[g][1]).toLowerCase().replace(/’/g, "'") : ""; mots[g] = REGLES.accents[plat(mot)] || mot; });
      return t;
    }) && mots;
  }
  /** « Article 6. Dépôt de garantie » et « 6. DÉPÔT DE GARANTIE » : « Dépôt de garantie ». Vide : trop long pour une question. */
  function partie(nom) {
    var t = regle(REGLES, "titre").exec(plat(nom));
    if (t) nom = nom.slice(t.indices.groups.name[0], t.indices.groups.name[1]);
    return nom.length > 46 ? "" : nom === nom.toUpperCase() ? nom.charAt(0) + nom.slice(1).toLowerCase() : nom;
  }
  /** Le titre du document, répété en haut de ses pages. */
  function memeTitre(a, b) {
    var x = mots3(a), y = mots3(b);
    return !x.length || x.filter(function (m) { return y.indexOf(m) >= 0; }).length >= 0.6 * Math.min(x.length, y.length || 1);
    function mots3(t) { return (plat(t).toLowerCase().match(/\w{3,}/g) || []).filter(function (m, i, l) { return l.indexOf(m) === i; }); }
  }

  /** Trois questions au plus, chacune avec la phrase qui y répond : [{ q, x }]. Aucune dans le doute, ni pour un document en anglais. */
  function premieres(doc) {
    if (doc.premieres) return doc.premieres;
    var R = REGLES, l = phrases(doc), nom = doc.nom.replace(/\.\w+$/, "").replace(/_/g, " "), signes = 0, debut = "", vus = 0, section = "";
    doc.pages.forEach(function (p) { p.forEach(function (t) { signes += t.length; if (debut.length < 600) debut += " " + t; }); });
    debut = plat(nom + debut.slice(0, 600));
    var mots = R.autre, court = signes <= COURT, date = R.regles.length - 1, saute = false, trouvees = [], parties = [], signee = [], precises = Object.create(null);
    [plat(nom), debut].some(function (t) { return R.sortes.some(function (x) { return regle(x, 0).test(t) && (mots = x.slice(1)); }); });
    function garder(liste, rang, famille, sujet, q, p, b, d) {
      if (!liste.some(function (o) { return o.rang === rang; })) liste.push({ rang: rang, famille: famille, sujet: sujet, q: q, x: l.filter(function (x) { return x.p === p && x.b === b && x.d <= d && d < x.f; })[0] });
    }
    var bonnes = R.regles.map(function (_, i) { return i; }).filter(function (i) { var x = R.regles[i]; return i < date && (court || x[4]) && (!x[5] || regle(x, 5).test(debut)); });
    doc.pages.forEach(function (blocs, p) {
      var tableau = false;
      blocs.forEach(function (t, b) {
        vus += t.length;
        if (vus > ASSEZ && !regle(R, "loin").test(plat(t))) { saute = true; return; }
        if (saute) { saute = false; section = ""; } // on ne sait plus dans quelle partie on est
        if (t.indexOf("|") >= 0) { // un tableau : sa première ligne dit ce qu'il contient, ses cases ne font pas une phrase
          if (!tableau) R.tableaux.forEach(function (x, i) { if (relever1(x[2], t, plat(t))) garder(trouvees, i - 99, x[0], x[1], x[1], p, b, 0); });
          tableau = true;
          return;
        }
        tableau = false;
        if (doc.titres && doc.titres[p + "," + b]) { section = partie(t); return; }
        var d = 0;
        t.split(/(?<=[.;!?…]) /).forEach(function (dit) {
          var ou = d, connue = false, tout = section ? section + " \u2014 " + dit : dit, lu;
          d += dit.length + 1;
          if (regle(R, "titre").test(plat(dit))) { section = partie(dit); return; }
          if (dit.length < (section ? 8 : 20) || dit.length > 420 || /^[^a-zà-ÿ\d:.]+$/.test(dit)) return;
          lu = plat(tout);
          bonnes.forEach(function (i) {
            var x = R.regles[i], dits = relever1(x[3], tout, lu);
            if (!dits) return;
            connue = true;
            garder(trouvees, i, x[0], x[1] || x[2], x[2].replace(/\{(\w+)(?: (\w+))?\}/g, function (_, k, mot) { return mot ? forme(k, dits[mot]) : dits[k] || { du: mots[0], le: mots[1], il: mots[2], ce: mots[3] }[k]; }), p, b, ou);
          });
          if (relever1(R.regles[date][3], dit, plat(dit))) garder(signee, 0, "date", "", R.regles[date][2], p, b, ou);
          if (connue) precises[section] = 1;
          else if (court && section && !regle(R, "ordinaire").test(plat(section)) && !memeTitre(section, nom) && dit.length >= 40) garder(parties, section, "partie", section, section + " : que " + (R.disent.indexOf(mots[1]) >= 0 ? "dit " : "prévoit ") + mots[1] + " ?", p, b, ou);
        });
      });
    });
    trouvees.sort(function (a, b) { return a.rang - b.rang; });
    var choisies = [], rangees = trouvees.concat(parties.filter(function (o) { return !precises[o.rang]; }).slice(0, 2), signee);
    [true, false].forEach(function (variees) { // d'abord une question par famille, puis de quoi compléter
      rangees.forEach(function (o) { if (choisies.length < 3 && !choisies.some(function (c) { return c.sujet === o.sujet || (variees && c.famille === o.famille); })) choisies.push(o); });
    });
    choisies.forEach(function (o) { o.q = o.q.replace(/'/g, "’"); });
    return (doc.premieres = choisies);
  }

  /** Tout ce que le document contient d'un genre (dates, montants, délais), dans l'ordre de lecture, sans redite. */
  function relever(doc, genre) {
    var vus = Object.create(null), l = [];
    phrases(doc).forEach(function (x) {
      var m, motif = MOTIFS[genre];
      motif.lastIndex = 0;
      while ((m = motif.exec(x.t))) {
        var v = (m[0].indexOf("(") < 0 ? m[0].replace(/\)\s*(?:de\s+|d['’])?/, " ") : m[0]).replace(/\s+/g, " ").trim(), cle = O.normer(v) + "|" + x.p + "|" + x.b;
        // « de 8 heures à 12 heures 30 » est un horaire, pas un délai.
        if (vus[cle] || (genre === "delais" && /h(?:eures?|ours?)$/i.test(v) && (/(?:^|\s)(?:à|de|dès|vers|from|at|to)\s$/i.test(x.t.slice(0, m.index)) || /^\s*\d/.test(x.t.slice(m.index + m[0].length))))) continue;
        vus[cle] = 1;
        l.push({ p: x.p, b: x.b, d: x.d + m.index, f: x.d + m.index + m[0].length, v: v, t: autour(x.t, m.index, m[0].length) });
      }
    });
    return l;
  }
  /** Quelques mots avant et après la valeur, coupés entre deux mots. */
  function autour(t, d, n) {
    var a = Math.max(0, d - 62), z = Math.min(t.length, d + n + 42);
    if (a) a = t.indexOf(" ", a) + 1;
    if (z < t.length) z = t.lastIndexOf(" ", z);
    return [(a ? "… " : "") + t.slice(a, d), t.slice(d, d + n), t.slice(d + n, Math.max(z, d + n)) + (z < t.length ? " …" : "")];
  }

  global.RagoriaVotre = { paragraphes: paragraphes, motsDePage: motsDePage, surligner: surligner, bords: bords, agrandir: agrandir, fermerPdf: fermerPdf, motsDeWord: motsDeWord, dezipper: dezipper, texteNu: texteNu, lire: lire, phrases: phrases, chercher: chercher, relever: relever, absents: absents, genre: genre, sujets: sujets, premieres: premieres, rediger: function (q) { return REDIGER.test(O.normer(q)); } };
  if (typeof document === "undefined") return;

  /* ——— Montrer ——— */
  var EN = document.documentElement.lang === "en", langue = EN ? "en" : "fr", bloc = document.getElementById("votre");
  if (!bloc) return;
  var T = EN ? {
    doc: "Your document", question: "Your question", trouve: "What it says", page: "The page",
    lecture: "Reading…", charge: "Loading the reader: 0.5 MB, once only…", avance: "Reading page {i} of {n}", lues: "{n} pages read on your device", lue: "Read on your device", debut: "The first {i} pages of {n}. Ragoria reads them all.", autre: "Choose another document",
    ecrire: "Type your question…", demander: "Ask", ou: "Or tap what you are looking for",
    genres: { dates: "Dates", montants: "Amounts", delais: "Time limits" },
    accueil: "Ask a question or tap a button. The page finds the passage and opens the right page.", attente: "Your document will open here, at the right place.",
    rien: "These words are not in the document.", rienT: "Try one it uses: a name, a number, a title.", un: "“{n}” is not in the document.", deux: "“{i}” and “{n}” are not in the document.", liste: { dates: "Here are the dates in your document:", montants: "Here are the amounts in your document:", delais: "Here are the time limits in your document:" },
    rediger: "Summarising, comparing or translating is work for Ragoria’s AI.", redigerT: "This page only finds passages.",
    ici: "It is written here", p: "page", feuille: "Page {i} of {n}", premiere: "Here is your document. It will open at the right place.", grand: "Enlarge the page", petit: "Make it smaller", texte: "Show the text only", image: "Show the real page", suite: "And {n} more.", vides: "{n} pages are images. This page cannot read them; Ragoria can.", vide: "One page is an image. This page cannot read it; Ragoria can.",
    prive: "Your document has not left this device", priveT: "To check, turn off the internet: your questions still work.", plus: "Ragoria goes further", plusT: "This page looks for your words. Ragoria understands the question, writes the answer, reads scans and searches all your files at once.", demo: "Try the online demo",
    erreurs: {
      photo: ["This is a photo.", "This page cannot read images. Ragoria reads the text of photos and scans."], scan: ["This PDF is a scan: its pages are images.", "This page cannot read them. Ragoria reads the text of scanned pages."],
      format: ["This page does not read this type of file.", "Choose a PDF, a Word document (.docx) or a text. Ragoria also reads Excel, PowerPoint and older Word files."], lourd: ["This document is too heavy for this page.", "Choose a file under 25 MB. Ragoria reads large files."],
      code: ["This PDF is protected by a password.", "Choose another document, or save a copy without a password."], ancien: ["Your browser is too old to read this document here.", "Try another browser."], reseau: ["The reader could not load.", "Check your connection and choose the file again."], illisible: ["This file could not be read.", "It may be damaged. Try another one."]
    }
  } : {
    doc: "Votre document", question: "Votre question", trouve: "Ce qui y est écrit", page: "La page",
    lecture: "Lecture…", charge: "Chargement du lecteur : 0,5 Mo, une seule fois…", avance: "Lecture de la page {i} sur {n}", lues: "{n} pages lues sur votre appareil", lue: "Lu sur votre appareil", debut: "Les {i} premières pages sur {n}. Ragoria lit tout.", autre: "Choisir un autre document",
    ecrire: "Écrivez votre question…", demander: "Demander", repond: "Ce document répond à ces questions", ou: "Ou touchez ce que vous cherchez",
    genres: { dates: "Les dates", montants: "Les montants", delais: "Les délais" },
    accueil: "Posez une question ou touchez un bouton. Le passage s’affiche et le document s’ouvre à la bonne page.", attente: "Votre document s’ouvrira ici, au bon endroit.",
    rien: "Ces mots ne sont pas dans le document.", rienT: "Essayez avec un mot qu’il emploie : un nom, un numéro, un titre.", un: "« {n} » n’est pas dans le document.", deux: "« {i} » et « {n} » ne sont pas dans le document.", liste: { dates: "Voici les dates de votre document :", montants: "Voici les montants de votre document :", delais: "Voici les délais de votre document :" },
    rediger: "Résumer, comparer ou traduire, c’est le travail de l’IA de Ragoria.", redigerT: "Cette page, elle, retrouve des passages.",
    ici: "C’est écrit ici", p: "page", feuille: "Page {i} sur {n}", premiere: "Voici votre document. Il s’ouvrira au bon endroit.", grand: "Agrandir la page", petit: "Réduire la page", texte: "Voir le texte seul", image: "Voir la vraie page", suite: "Et {n} autres.", vides: "{n} pages sont des images. Cette page ne sait pas les lire, Ragoria si.", vide: "Une page est une image. Cette page ne sait pas la lire, Ragoria si.",
    prive: "Votre document n’a pas quitté cet appareil", priveT: "Pour le vérifier, coupez internet : vos questions marchent encore.", plus: "Ragoria va plus loin", plusT: "Cette page cherche vos mots. Ragoria comprend la question, rédige la réponse, lit les scans et cherche dans tous vos dossiers à la fois.", demo: "Essayer la démo en ligne",
    erreurs: {
      photo: ["C’est une photo.", "Cette page ne sait pas lire les images. Ragoria lit le texte des photos et des scans."], scan: ["Ce PDF est un scan : ses pages sont des images.", "Cette page ne sait pas les lire. Ragoria lit le texte des pages scannées."],
      format: ["Cette page ne lit pas ce type de fichier.", "Choisissez un PDF, un Word (.docx) ou un texte. Ragoria lit aussi Excel, PowerPoint et les anciens Word."], lourd: ["Ce document est trop lourd pour cette page.", "Choisissez un fichier de moins de 25 Mo. Ragoria lit les gros fichiers."],
      code: ["Ce PDF est protégé par un mot de passe.", "Choisissez un autre document, ou enregistrez-en une copie sans mot de passe."], ancien: ["Votre navigateur est trop ancien pour lire ce document ici.", "Essayez avec un autre navigateur."], reseau: ["La lecture n’a pas pu démarrer.", "Vérifiez votre connexion, puis choisissez le fichier à nouveau."], illisible: ["Ce fichier n’a pas pu être lu.", "Il est peut-être abîmé. Essayez-en un autre."]
    }
  };
  var txt = O.txt, ico = O.ico, carte = bloc.querySelector(".vo-carte"), depot = bloc.querySelector(".vo-depot"), etat = bloc.querySelector(".vo-etat"), fin = bloc.querySelector(".vo-fin"), champ = document.getElementById("votre-fichier");
  var calme = global.matchMedia("(prefers-reduced-motion: reduce)").matches, doc = null, resultats = [], jeton = 0;
  var ouvert = null, vue = 0, dessin = null, tache = null, enTexte = false, loupe = false; // le passage ouvert, et la dernière page dessinée
  var DEMO = '<a class="vo-demo" href="' + (EN ? "/en/" : "/") + '#essayer" data-demo>' + T.demo + ico("i-arrow") + "</a>";
  function $(s) { return carte.querySelector(s); }
  function avec(t, i, n) { return t.replace("{i}", i).replace("{n}", n); }
  function titre(n, t) { return '<p class="es-titre"><b>' + n + "</b><span>" + t + "</span></p>"; }
  function aller(e, place) { e.scrollIntoView({ block: place || "start", behavior: calme ? "auto" : "smooth" }); }

  function afficher() {
    var plusieurs = doc.numeros && doc.pages.length > 1;
    var genres = ["dates", "montants", "delais"].map(function (g) { var n = relever(doc, g).length; return n ? '<button type="button" data-genre="' + g + '">' + T.genres[g] + "<b>" + n + "</b></button>" : ""; }).join("");
    var idees = questions().map(function (o) { return '<li><button type="button" data-question="' + txt(o.q) + '">' + ico("i-arrow") + "<span>" + txt(o.q) + (doc.numeros ? "<small>" + T.p + " " + (o.x.p + 1) + "</small>" : "") + "</span></button></li>"; }).join("");
    var themes = sujets(doc).map(function (x) { return '<button type="button" data-p="' + x.p + '" data-b="' + x.b + '">' + txt(x.nom) + "</button>"; }).join("");
    carte.innerHTML = '<div class="es-gauche"><div class="es-docs">' + titre(1, T.doc) + '<div class="vo-nom"><span class="es-mini es-m-net" aria-hidden="true"><i></i><i></i><i></i><i></i><i></i></span><p><b>' + txt(doc.nom) + "</b><small>" + (doc.total > doc.pages.length ? avec(T.debut, doc.pages.length, doc.total) : plusieurs ? avec(T.lues, 0, doc.pages.length) : T.lue) + '</small><button type="button" class="vo-autre">' + T.autre + "</button></p></div>" +
      (doc.vides ? '<p class="vo-vides">' + ico("i-scan") + "<span>" + txt(doc.vides > 1 ? avec(T.vides, 0, doc.vides) : T.vide) + "</span></p>" : "") + "</div>" +
      '<div class="es-demande">' + titre(2, T.question) + '<form class="es-form"><input type="text" id="votre-q" autocomplete="off" maxlength="160" enterkeyhint="search" aria-label="' + T.question + '" placeholder="' + T.ecrire + '"><button type="submit" aria-label="' + T.demander + '">' + ico("i-up") + "</button></form>" +
      (idees ? '<p class="es-aide">' + T.repond + '</p><ul class="es-idees">' + idees + "</ul>" : "") + (genres || themes ? '<p class="es-aide">' + T.ou + '</p><div class="vo-genres">' + genres + themes + "</div>" : "") + "</div></div>" +
      '<div class="es-droite"><div class="es-reponse" tabindex="-1">' + titre(3, T.trouve) + '<div class="es-texte" aria-live="polite"><p>' + T.accueil + '</p></div></div><div class="es-preuve" id="votre-preuve">' + titre(4, T.page) + '<div class="es-page"><p class="es-vide">' + T.attente + "</p></div></div></div>";
    fin.innerHTML = "<p>" + ico("i-lock") + "<span><b>" + T.prive + "</b>" + txt(T.priveT) + "</span></p><p>" + ico("i-bot") + "<span><b>" + T.plus + "</b>" + txt(T.plusT) + " " + DEMO + "</span></p>";
    depot.hidden = etat.hidden = true;
    offrir(false);
    carte.hidden = fin.hidden = false;
  }

  /** Ce que le document propose lui-même. Un navigateur trop ancien pour ces règles garde la question libre et les boutons. */
  function questions() {
    try { return EN ? [] : premieres(doc); } catch (e) { return []; }
  }

  /** Le champ de fichier suit la zone où déposer : sans elle, il n'a plus de nom, et c'est « Choisir un autre document » qui l'ouvre. */
  function offrir(oui) { champ.tabIndex = oui ? 0 : -1; champ.setAttribute("aria-hidden", String(!oui)); }

  /** Ouvre le document au passage `k`. */
  function ouvrir(k, geste) {
    ouvert = resultats[k];
    Array.prototype.forEach.call(carte.querySelectorAll(".es-texte [data-k]"), function (b) { b.classList.toggle("on", +b.getAttribute("data-k") === k); });
    var montre = montrer(ouvert);
    if (geste && $(".es-preuve").getBoundingClientRect().top > global.innerHeight - 190) aller($(".es-preuve"));
    return montre;
  }
  /** Avant toute question, et quand rien ne répond : la première page du PDF, ou l'attente. */
  function accueillir() {
    resultats = [];
    if (doc.pdf) montrer({ p: 0, debut: true });
    else attendre();
  }
  function attendre() { vue++; $(".es-page").innerHTML = '<p class="es-vide">' + T.attente + "</p>"; }

  /** Montre la page d'un passage : la vraie page d'un PDF ; son texte pour un Word, à la demande, ou si elle ne se dessine pas bien. */
  function montrer(r) {
    var moi = ++vue, cadre;
    if (tache) tache.cancel();
    if (!doc.pdf || (enTexte && !r.debut)) { ouvrirTexte(r); return Promise.resolve(); }
    if (!$(".vo-vue")) feuille(r, "vo-page", '<div class="vo-vue vo-attend" tabindex="0"></div>', r.debut ? "" : T.grand);
    cadre = $(".vo-vue");
    cadre.classList.add("tourne");
    var tard = new Promise(function (_, non) { setTimeout(non, 9000); });
    return Promise.race([dessiner(r, cadre.clientWidth), tard]).then(function (d) { if (moi === vue) poser(r, d); }, function () { if (moi === vue) (r.debut ? attendre : ouvrirTexte)(r); });
  }
  /** La feuille ouverte : où l'on est, ce qu'elle montre, et l'autre façon de la voir. */
  function feuille(r, genre, corps, outil) {
    var n = r.p + 1;
    $(".es-page").innerHTML = (r.debut ? '<p class="es-ici es-libre">' + ico("i-file") + "<span>" + T.premiere : '<p class="es-ici">' + ico("i-ici") + "<span>" + T.ici + (doc.numeros ? ", " + T.p + " " + n : "")) + '</span></p><article class="es-feuille ' + genre + '"><header><span>' + txt(doc.nom) + "</span>" + (doc.numeros ? "<span>" + avec(T.feuille, n, doc.total) + "</span>" : "") + "</header>" + corps + "</article>" +
      (outil || enTexte ? '<p class="vo-outils">' + (outil ? '<button type="button" data-loupe>' + outil + "</button>" : "") + '<button type="button" data-texte>' + (outil ? T.texte : T.image) + "</button></p>" : "");
  }
  /** La page, dessinée ici par pdf.js, et ses traits de surligneur. Rejette si la phrase n'y est pas nettement : le texte de la page la montre alors. */
  function dessiner(r, place) {
    var mien = doc, cle = [r.p, place, loupe, r.debut].join();
    if (dessin && dessin.doc === doc && dessin.cle === cle) return Promise.resolve(dessin).then(avecTraits);
    return doc.pdf.getPage(r.p + 1).then(function (page) {
      return page.getTextContent().then(function (c) {
        var un = page.getViewport({ scale: 1 }), d = { doc: mien, cle: cle, mots: motsDePage(c.items, un), toile: document.createElement("canvas") };
        d.zoom = r.debut ? 1 : agrandir(d.mots, un.height / un.width, place) * (loupe ? 1.7 : 1);
        avecTraits(d);
        // Deux points par pixel au plus, et neuf millions en tout : un petit téléphone garde sa mémoire.
        var fin = page.getViewport({ scale: Math.min(Math.min(global.devicePixelRatio || 1, 2) * place * d.zoom / un.width, Math.sqrt(9e6 / un.width / un.height)) });
        d.toile.width = Math.round(fin.width); d.toile.height = Math.round(fin.height);
        var travail = tache = page.render({ canvas: d.toile, viewport: fin, background: "#fff" });
        return travail.promise.then(function () {
          if (tache === travail) tache = null;
          page.cleanup();
          d.fait = true;
          if (mien === doc) dessin = d;
          return d;
        });
      });
    }).then(avecTraits);
    function avecTraits(d) {
      d.traits = r.debut ? [] : surligner(d.mots, mien.pages[r.p], r);
      if ((!r.debut && !d.traits.length) || (d.fait && !encre(d, r.debut ? [[0, 0, 100, 100]] : d.traits))) throw new Error("absente");
      return d;
    }
  }
  /** Y a-t-il de l'encre à ces endroits ? Une image ou une police que le navigateur n'a pas su dessiner laisse un blanc. */
  function encre(d, zones) {
    var l = d.toile.width, h = d.toile.height, bas = 255, haut = 0, somme = 0, n = 0;
    zones.forEach(function (m) {
      var points = d.toile.getContext("2d").getImageData(Math.floor(m[0] / 100 * l), Math.floor(m[1] / 100 * h), Math.max(1, Math.ceil((m[2] - m[0]) / 100 * l)), Math.max(1, Math.ceil((m[3] - m[1]) / 100 * h))).data;
      for (var i = 0; i < points.length; i += 4) { var clarte = (points[i] + 2 * points[i + 1] + points[i + 2]) / 4; bas = Math.min(bas, clarte); haut = Math.max(haut, clarte); somme += clarte; n++; }
    });
    d.sombre = somme / n < 140; // un bandeau de couleur : le jaune ne s'y voit pas, un cadre si
    return haut - bas > 60;
  }
  /** Pose la page dessinée dans la feuille, ouverte à l'endroit surligné. */
  function poser(r, d) {
    feuille(r, "vo-page", '<div class="vo-vue" tabindex="0"><div class="vo-papier' + (d.sombre ? " sombre" : "") + '" style="width:' + d.zoom * 100 + '%">' + d.traits.map(function (m, i) { return '<i style="--k:' + i + ";left:" + m[0] + "%;top:" + m[1] + "%;width:" + (m[2] - m[0]) + "%;height:" + (m[3] - m[1]) + '%"></i>'; }).join("") + "</div></div>", r.debut ? "" : loupe ? T.petit : T.grand);
    var papier = $(".vo-papier");
    d.toile.setAttribute("role", "img");
    d.toile.setAttribute("aria-label", avec(T.feuille, r.p + 1, doc.total) + (r.debut ? "" : ". " + T.ici + " : " + (r.v || r.t)));
    papier.insertBefore(d.toile, papier.firstChild);
    viser();
  }
  /** La fenêtre sur la page va au surligneur. Le texte tient en largeur : elle part de sa marge ; sinon, de la phrase. */
  function viser() {
    var cadre = $(".vo-vue"), papier = $(".vo-papier"), d = dessin;
    if (!papier || !d.traits.length) return;
    var e = bords(d.mots), phrase = Math.min.apply(null, d.traits.map(function (m) { return m[0]; }));
    cadre.scrollLeft = ((d.zoom * (e[1] - e[0]) > 101 ? phrase : Math.min(e[0], phrase)) - 2.5) / 100 * papier.offsetWidth;
    cadre.scrollTop = d.traits[0][1] / 100 * papier.offsetHeight - cadre.clientHeight * 0.34;
  }
  /** Le texte de la page : pour un Word, pour une page que le navigateur n'a pas su dessiner, ou à la demande. */
  function ouvrirTexte(r) {
    var z = r.z === undefined ? r.b : r.z;
    var corps = doc.pages[r.p].map(function (t, b) {
      if (b < r.b || b > z) return "<p>" + txt(t) + "</p>";
      if (b !== r.b || z > r.b) return "<p><mark>" + txt(t) + "</mark></p>";
      return "<p>" + txt(t.slice(0, r.d)) + "<mark>" + txt(t.slice(r.d, r.f)) + "</mark>" + txt(t.slice(r.f)) + "</p>";
    }).join("");
    feuille(r, "", '<div class="es-corps vo-corps" tabindex="0">' + corps + "</div>");
    var zone = $(".vo-corps"), vu = zone.querySelector("mark");
    // La page s'ouvre au début d'un paragraphe, avec celui d'avant quand il est court.
    var bloc1 = vu.closest("p"), avant = bloc1.previousElementSibling, y = vu.getBoundingClientRect().top;
    if (avant && y - avant.getBoundingClientRect().top < 130) bloc1 = avant;
    zone.scrollTop = Math.max(0, (y - bloc1.getBoundingClientRect().top > 180 ? y - 40 : bloc1.getBoundingClientRect().top) - zone.getBoundingClientRect().top);
  }
  function repondre(html) {
    var zone = $(".es-texte"), cadre = $(".es-reponse"), demandee = O.normer($("#votre-q").value);
    Array.prototype.forEach.call(carte.querySelectorAll("[data-question]"), function (b) { if (O.normer(b.getAttribute("data-question")) === demandee) b.setAttribute("aria-current", "true"); else b.removeAttribute("aria-current"); });
    zone.classList.remove("venu"); void zone.offsetWidth; zone.classList.add("venu");
    zone.innerHTML = html;
    var haut = cadre.getBoundingClientRect().top;
    if (haut > global.innerHeight - 190 || haut < 60) global.scrollBy({ top: haut - Math.min(global.innerHeight * 0.3, 220), behavior: calme ? "auto" : "smooth" });
  }
  function renvoi(k, r) { return '<a class="cite" href="#votre-preuve" data-k="' + k + '" aria-label="' + T.ici + (doc.numeros ? ", " + T.p + " " + (r.p + 1) : "") + '">' + (doc.numeros ? T.p + "\u00a0" + (r.p + 1) : k + 1) + "</a>"; }
  function passages() {
    repondre('<ul class="vo-passages">' + resultats.map(function (r, k) {
      var t = r.t.length > 330 ? r.t.slice(0, r.t.lastIndexOf(" ", 320)) + " …" : r.t;
      // Le titre ou la phrase qui annonce : sans lui, « marchés de travaux : cent millions » ne dit pas de quels marchés.
      var sous = r.sous && r.sous !== r.t ? "<small>" + txt(r.sous.length > 130 ? r.sous.slice(0, r.sous.lastIndexOf(" ", 124)) + " …" : r.sous) + "</small>" : "";
      return "<li>" + sous + "<span>" + txt(t) + "</span> " + renvoi(k, r) + "</li>";
    }).join("") + "</ul>");
    ouvrir(0);
  }
  function releve(genre, annonce) {
    var tous = relever(doc, genre);
    resultats = tous.slice(0, 150);
    repondre((annonce ? "<p>" + txt(annonce) + "</p>" : "") + '<ol class="vo-releve">' + resultats.map(function (r, k) { return '<li><button type="button" data-k="' + k + '"><b>' + txt(r.v) + (doc.numeros ? "<small>" + T.p + " " + (r.p + 1) + "</small>" : "") + "</b>" + (r.t[0] || r.t[2] ? "<span>" + txt(r.t[0]) + "<strong>" + txt(r.t[1]) + "</strong>" + txt(r.t[2]) + "</span>" : "") + "</button></li>"; }).join("") + "</ol>" + (tous.length > 150 ? '<p class="vo-suite">' + avec(T.suite, 0, tous.length - 150) + "</p>" : ""));
    ouvrir(0);
  }
  function demander(q) {
    q = q.trim();
    if (!q) { $("#votre-q").focus(); return; }
    if (REDIGER.test(O.normer(q))) { accueillir(); repondre('<div class="es-hors">' + ico("i-bot") + "<p><strong>" + txt(T.rediger) + "</strong> " + txt(T.redigerT) + " " + DEMO + "</p></div>"); return; }
    // Une question que le document propose a déjà sa réponse : la chercher en trouverait d'autres qui lui ressemblent.
    var su = questions().filter(function (o) { return O.normer(o.q) === O.normer(q); })[0];
    resultats = su ? [avecSuite(doc, su.x)] : chercher(doc, q, langue);
    if (resultats.length) { passages(); return; }
    var g = genre(q), a = absents(doc, q, langue), dit = a.length === 1 ? avec(T.un, 0, a[0]) : a.length ? avec(T.deux, a[0], a[1]) : "";
    if (T.liste[g] && relever(doc, g).length) { releve(g, (dit ? dit + " " : "") + T.liste[g]); return; }
    accueillir();
    repondre('<div class="es-hors">' + ico("i-vide") + "<p><strong>" + txt(dit || T.rien) + "</strong> " + txt(T.rienT) + "</p></div>");
  }

  /** La même page, vue autrement ; le clavier reste sur le bouton touché. */
  function revoir(bouton) { montrer(ouvert).then(function () { var b = $(bouton); if (b) b.focus({ preventScroll: true }); }); }

  var ADRESSES = { pdf: bloc.getAttribute("data-pdf"), ouvrier: bloc.getAttribute("data-ouvrier"), images: bloc.getAttribute("data-images") };
  /** Pendant que la personne cherche son fichier : le lecteur de PDF arrive, et la lecture commence aussitôt le choix fait. */
  function precharger() { lecteurPdf(ADRESSES).catch(function () { /* la lecture le redemandera et dira ce qui manque */ }); }
  /** Point d'entrée : un fichier choisi ou déposé. */
  function prendre(fichier) {
    var moi = ++jeton;
    function dire(titre, suite) { etat.innerHTML = "<b>" + txt(titre) + "</b><span>" + suite + "</span>"; etat.hidden = false; }
    offrir(true);
    depot.hidden = false; carte.hidden = fin.hidden = true;
    depot.classList.add("lit"); etat.classList.remove("refus");
    dire(fichier.name, /\.pdf$/i.test(fichier.name) && !atelier ? T.charge : T.lecture);
    return lire(fichier, function (i, n) { if (moi === jeton) etat.lastChild.textContent = avec(T.avance, i, n); }, ADRESSES).then(function (d) {
      if (moi !== jeton) { fermerPdf(d); return; }
      depot.classList.remove("lit");
      fermerPdf(doc);
      doc = d; resultats = []; dessin = null; enTexte = loupe = false;
      afficher();
      aller(bloc);
      var calmee = ++vue; // rien de l'ancien document ne se pose sur le nouveau
      if (doc.pdf) setTimeout(function () { if (calmee === vue) accueillir(); }, calme ? 0 : 500); // la page a fini de défiler
      // Au doigt, le clavier cacherait la carte : c'est elle qui prend la place, pas la zone de saisie.
      (global.matchMedia("(pointer: coarse)").matches ? carte : $("#votre-q")).focus({ preventScroll: true });
    }).catch(function (e) {
      if (moi !== jeton) return;
      var cle = T.erreurs[e && e.message] ? e.message : "illisible", x = T.erreurs[cle];
      depot.classList.remove("lit"); etat.classList.add("refus");
      dire(x[0], txt(x[1]) + (/^(?:photo|scan|format|lourd)$/.test(cle) ? " " + DEMO : ""));
    }).then(function () { champ.value = ""; }); // le même fichier peut être repris
  }
  carte.addEventListener("submit", function (e) { e.preventDefault(); var c = $("#votre-q"); if (global.matchMedia("(pointer: coarse)").matches) c.blur(); demander(c.value); });
  carte.addEventListener("click", function (e) {
    var g = e.target.closest("[data-genre]"), s = e.target.closest("[data-b]"), k = e.target.closest("[data-k]"), d = e.target.closest("[data-question]");
    if (e.target.closest(".vo-autre")) champ.click();
    if (g || s) $("#votre-q").value = "";
    if (d) { $("#votre-q").value = d.getAttribute("data-question"); demander(d.getAttribute("data-question")); }
    if (g) releve(g.getAttribute("data-genre"));
    if (s) { var p = +s.getAttribute("data-p"), b = +s.getAttribute("data-b"); resultats = [avecSuite(doc, phrases(doc).filter(function (x) { return x.p === p && x.b === b; })[0])]; passages(); }
    if (k) { e.preventDefault(); ouvrir(+k.getAttribute("data-k"), true); }
    if (e.target.closest("[data-loupe]")) { loupe = !loupe; revoir("[data-loupe]"); }
    if (e.target.closest("[data-texte]")) { enTexte = !enTexte; revoir("[data-texte]"); }
  });
  var largeur = global.innerWidth;
  global.addEventListener("resize", function () { if (global.innerWidth !== largeur) { largeur = global.innerWidth; viser(); } }); // téléphone tourné
  global.RagoriaVotre.prendre = prendre;
  global.RagoriaVotre.precharger = precharger;
})(typeof window === "undefined" ? globalThis : window);
