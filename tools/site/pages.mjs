// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Écrit ce que les pages du site ont en commun (ADR-0123) : en-tête, pied, pictogrammes employés, carte de l'essai,
// versions des fichiers ; et fabrique en entier les pages de métier, la page Sécurité, le plan du site.
//   node tools/site/pages.mjs            met tout à jour
//   node tools/site/pages.mjs --verifier dit ce qui n'est plus à jour (site/tests/pages.test.mjs le contrôle aussi)
import { createHash } from "node:crypto";
import { existsSync, mkdirSync, readFileSync, readdirSync, writeFileSync } from "node:fs";
import { dirname, join, posix } from "node:path";
import { fileURLToPath } from "node:url";
import vm from "node:vm";
import { VERSION_VENTE } from "../../site/api/_editeur.js";
import { archivistes } from "./archivistes.mjs";
import { assistance } from "./assistance.mjs";
import { METIERS, SITE as ADRESSE, avis, entete, pageEntiere, pictogrammes, pied, votre } from "./gabarit.mjs";
import { installer } from "./installer.mjs";
import { PAGES_JURIDIQUES, juridique, texteVente } from "./juridique.mjs";
import { PAGES_METIER, corpsMetier } from "./metiers.mjs";
import { desFiches, ecrireSavoir, passages } from "./savoir.mjs";
import { securite } from "./securite.mjs";
import { PRIX, tarifs } from "./tarifs.mjs";

const SITE = join(dirname(fileURLToPath(import.meta.url)), "../../site");
const lire = (f) => readFileSync(join(SITE, f), "utf8");

export function charger(langue) {
  const window = {};
  const contexte = vm.createContext({ window });
  for (const f of [`essai-${langue}.js`, "essai.js"]) vm.runInContext(lire(f), contexte);
  return { E: window.RAGORIA_ESSAI, moteur: window.RagoriaEssai };
}

/** La carte de l'essai telle que le script la montre : lisible sans script, par un moteur de recherche, sans saut. */
function essai(html, langue) {
  const metier = html.match(/id="essai" data-metier="([a-z]+)"/)?.[1];
  if (!metier || !existsSync(join(SITE, `essai-${langue}.js`))) return html;
  const { E, moteur } = charger(langue);
  const m = E.metiers.find((x) => x.id === metier);
  const poser = (h, nom, contenu) => h.replace(new RegExp(`(<!-- essai:${nom} -->)[\\s\\S]*?(<!-- /essai:${nom} -->)`), (_, a, b) => a + contenu + b);
  return poser(poser(poser(html, "metiers", moteur.vueMetiers(E, metier)), "carte", moteur.vueCarte(m, langue)), "lien", moteur.vueLien(m));
}

/** « style.css?v=1a2b3c4d » : la version vient du contenu ; un fichier changé est toujours rechargé, un fichier inchangé jamais. */
const empreintes = new Map();
function version(fichier) {
  if (!empreintes.has(fichier)) empreintes.set(fichier, createHash("sha256").update(readFileSync(join(SITE, fichier))).digest("hex").slice(0, 8));
  return empreintes.get(fichier);
}
/** L'image fixe de l'assistante (le bouton, la page sans script) : le même dessin que dans le chat, sans ce qui ne sert qu'à l'animer. */
const PORTRAIT = (() => {
  const window = {};
  vm.runInNewContext(lire("dossi.js"), { window });
  return `${window.RagoriaDossi.dessin({ geste: "accueille", vue: "visage", fixe: true }).replace(/ data-d="[^"]*"| aria-hidden="true"| focusable="false"/g, "")}\n`;
})();
empreintes.set("dossi.svg", createHash("sha256").update(PORTRAIT).digest("hex").slice(0, 8));
function versions(html, page) {
  return html.replace(/((?:href|src|data-(?:script|pdf|ouvrier|style|essai|moteur|fiches|suivi|suivi-style|dossi|conseil))=")([\w./-]+\.(?:css|js)|\/dossi\.svg)(?:\?v=\w+)?(")/g, (tout, a, chemin, b) => {
    const f = chemin.startsWith("/") ? chemin.slice(1) : posix.join(posix.dirname(page), chemin);
    return empreintes.has(f) || existsSync(join(SITE, f)) ? `${a}${chemin}?v=${version(f)}${b}` : tout;
  });
}

/** Pictogrammes posés par les scripts de l'essai, en plus de ceux écrits dans la page. */
const poses = (...fichiers) => fichiers.flatMap((f) => [...lire(f).matchAll(/"(i-[a-z]+)"/g)].map((m) => m[1]));
const DE_L_ESSAI = poses("essai.js", "votre.js"), DE_L_ASSISTANT = poses("assistant.js");

/** Ce que l'assistant propose sur chaque page : écrit avec les réponses toutes prêtes, et chaque question a la sienne. */
const IDEES = Object.fromEntries(["fr", "en"].map((l) => {
  const window = {};
  vm.runInNewContext(lire(`questions-${l}.js`), { window });
  return [l, window.RAGORIA_QUESTIONS.idees];
}));
const idees = (langue, chemin) => IDEES[langue][Object.keys(IDEES[langue]).find((k) => k !== "/" && chemin.startsWith(k)) || "/"];

/** Une page de site/ (« en/connecteurs/index.html ») avec ses parties communes à jour. */
export function harmoniser(html, page) {
  const langue = page.startsWith("en/") ? "en" : "fr";
  const chemin = `/${page.replace(/^en\//, "").replace(/index\.html$/, "")}`;
  const jumelle = langue === "fr" ? `en/${page}` : page.slice(3);
  const autre = existe(jumelle) ? `/${jumelle.replace(/index\.html$/, "")}` : langue === "fr" ? "/en/" : "/";
  let h = html
    .replace(/<header class="nav"[\s\S]*?<\/header>/, () => entete({ langue, chemin, autre }))
    .replace(/<footer class="foot">[\s\S]*?<\/footer>/, () => pied({ langue, chemin, idees: idees(langue, chemin), prix: PRIX }));
  if (!/src="\/?menu\.js/.test(h)) h = h.replace(/(<script src="(\/?)(?:pages|app)\.js)/, '<script src="$2menu.js" defer></script>\n$1');
  if (!/src="\/assistant\.js/.test(h)) h = h.replace("</body>", '<script src="/assistant.js" defer></script>\n</body>');
  if (chemin !== "/") h = h.replace(/<!-- formulaire -->[\s\S]*?<!-- \/formulaire -->/, () => formulaire(langue));
  h = h.replace(/<!-- votre -->[\s\S]*?<!-- \/votre -->/, () => `<!-- votre -->${votre(langue)}<!-- /votre -->`);
  h = essai(h, langue).replace(/<!-- avis -->[\s\S]*?<!-- \/avis -->/, () => `<!-- avis -->${avis(langue)}<!-- /avis -->`);
  const sansDefs = h.replace(/<symbol\b[\s\S]*?<\/symbol>/g, "");
  const ids = [...sansDefs.matchAll(/href="#(i-[a-z]+)"/g)].map((m) => m[1]).concat(DE_L_ASSISTANT);
  h = h.replace(/<!-- Pictogrammes[^>]*-->(?:\s*<svg width="0" height="0"[\s\S]*?<\/defs>\s*<\/svg>)?/, () => pictogrammes(h.includes('id="essai"') ? ids.concat(DE_L_ESSAI) : ids));
  h = h.replace(/https:\/\/ragoria\.vercel\.app\/media\/(?:og|apercu\/[a-z-]+)\.jpg(?:\?v=\w+)?/g, () => `${ADRESSE}${apercu(chemin.replace(/\//g, "") || "accueil", langue)}`);
  h = donnees(questions(h, langue), langue);
  return versions(langue === "fr" ? insecables(h) : h, page);
}

/** Un « ? », un « » » ou « 000 FCFA » ne se retrouve jamais seul au début d'une ligne. Ne touche qu'au texte lu : ni les
    balises, ni les scripts, ni le code, ni la carte de l'essai, que son script réécrit à l'identique. */
function insecables(html) {
  const garder = /(<!-- essai:(\w+) -->[\s\S]*?<!-- \/essai:\2 -->|<(script|style|pre|code|textarea|title)\b[\s\S]*?<\/\3>|<!--[\s\S]*?-->|<[^>]+>)/;
  const [tete, ...reste] = html.split(/(?=<body)/);
  let sortie = tete, suite = reste.join("");
  while (suite) {
    const m = suite.match(garder), texte = m ? suite.slice(0, m.index) : suite;
    sortie += texte
      .replace(/ (?=[?:;»%])/g, "\u00a0").replace(/« /g, "«\u00a0")
      .replace(/(\d) (?=\d{3}(?!\d)|(?:FCFA|[GMK]o|\$|€)(?!\p{L}))/gu, "$1\u00a0");
    sortie += m ? m[0] : "";
    suite = m ? suite.slice(m.index + m[0].length) : "";
  }
  return sortie;
}

/** Le formulaire de téléchargement : écrit sur l'accueil, repris tel quel par la page « Installer » (download.js l'ouvre). */
function formulaire(langue) {
  return lire(langue === "en" ? "en/index.html" : "index.html").match(/<!-- formulaire -->[\s\S]*?<!-- \/formulaire -->/)[0];
}

/** Les trois forfaits et leur comparaison, écrits sur l'accueil et repris par la page « Tarifs » (ADR-0138). */
function forfaits(langue) {
  const h = lire(langue === "en" ? "en/index.html" : "index.html"), i = h.indexOf('<div class="plans">'), j = h.indexOf("</details>", i) + 10, base = langue === "en" ? "/en/" : "/";
  if (i < 0 || j < 10) throw new Error("les forfaits ne sont plus sur l'accueil");
  return h.slice(i, j).replace(/(<a\b[^>]*? href=")#/g, `$1${base}#`); // les liens, pas les pictogrammes
}

/** Version et poids des applications en ligne, tels que l'accueil les annonce. */
function versionsEnLigne(langue) {
  const h = lire(langue === "en" ? "en/index.html" : "index.html");
  const [, version, poids] = h.match(/id="dl-meta">\D*([\d.]+) · (\d+\s\w+)</), [, poidsAndroid] = h.match(/<span class="dl-meta">\D*[\d.]+ · (\d+\s\w+) ·/);
  return { version, poids, poidsAndroid };
}

/** Les questions fréquentes de l'accueil, redites aux moteurs de recherche et aux assistants dans le format qu'ils lisent. */
function questions(html, langue) {
  const l = [...html.matchAll(/<details><summary>([\s\S]*?)<\/summary><p>([\s\S]*?)<\/p><\/details>/g)];
  if (!html.includes('id="faq"') || !l.length) return html;
  const nu = (s) => s.replace(/<[^>]+>/g, "").replace(/&amp;/g, "&").replace(/\s+/g, " ").trim();
  const donnees = { "@context": "https://schema.org", "@type": "FAQPage", inLanguage: langue, mainEntity: l.map(([, q, r]) => ({ "@type": "Question", name: nu(q), acceptedAnswer: { "@type": "Answer", text: nu(r) } })) };
  const balise = `<script type="application/ld+json" data-faq>${JSON.stringify(donnees).replace(/</g, "\\u003c")}</script>`;
  return /<script type="application\/ld\+json" data-faq>/.test(html) ? html.replace(/<script type="application\/ld\+json" data-faq>[\s\S]*?<\/script>/, () => balise) : html.replace("</head>", () => `${balise}\n</head>`);
}

/** Le film de l'accueil, annoncé aux moteurs de recherche. */
function donnees(html, langue) {
  const film = html.match(/href="(\/media\/film\/[\w-]+\.mp4)" data-film/), ecran = html.match(/data-affiche="([^"]+)"[^>]*aria-label="([^"]+)"/);
  if (!film || !ecran) return html;
  const d = { "@context": "https://schema.org", "@type": "VideoObject", name: langue === "en" ? "Ragoria in 32 seconds" : "Ragoria en 32 secondes", description: ecran[2], thumbnailUrl: [ADRESSE + ecran[1]], contentUrl: ADRESSE + film[1], uploadDate: "2026-12-31T00:00:00+01:00", duration: "PT32S", inLanguage: langue };
  const balise = `<script type="application/ld+json" data-video>${JSON.stringify(d).replace(/</g, "\\u003c")}</script>`;
  return /<script type="application\/ld\+json" data-video>/.test(html) ? html.replace(/<script type="application\/ld\+json" data-video>[\s\S]*?<\/script>/, () => balise) : html.replace("</head>", () => `${balise}\n</head>`);
}

/* Pages fabriquées en entier. Les autres (accueil, connecteurs, développeurs…) gardent leur contenu écrit à la main. */
const FABRIQUEES = new Map();
for (const langue of ["fr", "en"]) {
  const racine = langue === "en" ? "en/" : "";
  const ajouter = (nom, c) => FABRIQUEES.set(`${racine}${nom}/index.html`, () => pageEntiere({ langue, chemin: `/${nom}/`, apercu: apercu(nom, langue), ...c }));
  ajouter("archivistes", archivistes(langue));
  ajouter("securite", securite(langue));
  ajouter("assistance", assistance(langue));
  for (const nom of PAGES_JURIDIQUES) ajouter(nom, juridique(langue, nom));
  ajouter("installer", installer(langue, versionsEnLigne(langue)));
  ajouter("tarifs", tarifs(langue, forfaits(langue)));
  for (const nom of Object.keys(PAGES_METIER)) {
    const { titre, description } = PAGES_METIER[nom][langue];
    ajouter(nom, { titre, description, essai: true, corps: corpsMetier(langue, nom) });
  }
}
/** Image montrée quand on partage la page (WhatsApp, LinkedIn). À défaut, celle de l'accueil. La version force une image
    changée à être relue par ces services. */
function apercu(nom, langue) {
  const f = [nom, "accueil"].map((n) => `media/apercu/${n}-${langue}.jpg`).find((x) => existsSync(join(SITE, x)));
  return `/${f}?v=${version(f)}`;
}

const surDisque = readdirSync(SITE, { recursive: true }).map((f) => f.split("\\").join("/")).filter((f) => f.endsWith(".html") && !f.includes("node_modules"));
const existe = (page) => FABRIQUEES.has(page) || surDisque.includes(page);
export const PAGES = [...new Set([...surDisque, ...FABRIQUEES.keys()])].sort();

/** Politique de contenu : la page n'exécute que ses propres fichiers et les petits scripts qu'elle contient, reconnus à leur
    empreinte. Un script ajouté par quelqu'un d'autre ne s'exécute pas. Les pages servies par api/ gardent leurs propres règles. */
function politique(reglages, pages) {
  const enLigne = new Set(pages.flatMap((h) => [...h.matchAll(/<script>([\s\S]*?)<\/script>/g)].map((m) => m[1])));
  const empreintes = [...enLigne].map((s) => `'sha256-${createHash("sha256").update(s).digest("base64")}'`).sort();
  const regle = ["default-src 'self'", `script-src 'self' ${empreintes.join(" ")}`, "style-src 'self' 'unsafe-inline'", "img-src 'self' data:", "object-src 'none'", "base-uri 'none'", "form-action 'self'"].join("; ");
  const r = JSON.parse(reglages);
  const entetes = r.headers.find((h) => h.source.includes("?!api/")).headers;
  const csp = entetes.find((e) => e.key === "Content-Security-Policy");
  if (csp) csp.value = regle; else entetes.push({ key: "Content-Security-Policy", value: regle });
  return `${JSON.stringify(r, null, 2)}\n`;
}

/** Tout ce que le site doit contenir : { fichier : contenu }. */
export function fabriquer() {
  const sorties = new Map();
  for (const page of PAGES) {
    const source = FABRIQUEES.has(page) ? FABRIQUEES.get(page)() : lire(page);
    sorties.set(page, page === "404.html" ? versions(source, page) : harmoniser(source, page));
  }
  const publiques = PAGES.filter((p) => !/^(404\.html|acheter\/)/.test(p));
  const adresse = (p) => `${ADRESSE}/${p.replace(/index\.html$/, "")}`;
  sorties.set("sitemap.xml", `<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">
${publiques.map((p) => {
    const fr = p.replace(/^en\//, ""), en = `en/${fr}`;
    const paires = publiques.includes(fr) && publiques.includes(en) ? `<xhtml:link rel="alternate" hreflang="fr" href="${adresse(fr)}"/><xhtml:link rel="alternate" hreflang="en" href="${adresse(en)}"/>` : "";
    return `  <url><loc>${adresse(p)}</loc>${paires}</url>`;
  }).join("\n")}
</urlset>
`);
  sorties.set("dossi.svg", PORTRAIT);
  // Ce que l'assistant du site peut citer : les pages elles-mêmes, jamais un texte écrit à part (ADR-0135).
  const savoir = (l) => [...desFiches(lire(`questions-${l}.js`)), ...PAGES.filter((p) => p !== "404.html" && p.startsWith("en/") === (l === "en")).flatMap((p) => passages(sorties.get(p), `/${p.replace(/index\.html$/, "")}`))];
  sorties.set("api/_savoir.js", ecrireSavoir({ fr: savoir("fr"), en: savoir("en") }));
  // Chaque commande garde la version des conditions qu'elle a acceptée, et l'empreinte de son texte (ADR-0137).
  // Un texte déjà publié ne change plus : pour le corriger, on publie une nouvelle version.
  const vente = texteVente(), trace = createHash("sha256").update(vente).digest("hex"), versionsVente = existe("textes/versions.json") ? JSON.parse(lire("textes/versions.json")) : {};
  if (versionsVente[VERSION_VENTE] && versionsVente[VERSION_VENTE] !== trace && !process.env.RAGORIA_REFAIRE_VERSION) throw new Error(`Le texte des conditions de vente a changé : donnez-lui une nouvelle date dans site/api/_editeur.js (VERSION_VENTE). Version ${VERSION_VENTE} jamais publiée ? Relancez avec RAGORIA_REFAIRE_VERSION=1.`);
  sorties.set("textes/versions.json", `${JSON.stringify({ ...versionsVente, [VERSION_VENTE]: trace }, null, 2)}\n`);
  sorties.set(`textes/conditions-vente-${VERSION_VENTE}.txt`, vente);
  sorties.set("api/_conditions.js", `// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Écrit par tools/site/pages.mjs : la version des conditions de vente en vigueur, et l'empreinte SHA-256 de son texte.
export const CONDITIONS = ${JSON.stringify({ version: VERSION_VENTE, texte: `/textes/conditions-vente-${VERSION_VENTE}.txt`, empreinte: trace })};
`);
  sorties.set("vercel.json", politique(lire("vercel.json"), [...sorties.values()]));
  sorties.set("robots.txt", `User-agent: *\nDisallow: /api/\n\nSitemap: ${ADRESSE}/sitemap.xml\n`);
  // Dossi aide aussi dans l'application (ADR-0143) : le même dessin, recopié, pour n'en garder qu'un seul.
  sorties.set("../apps/web/src/dossi.js", lire("dossi.js"));
  return sorties;
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const verifier = process.argv.includes("--verifier");
  let retard = 0;
  for (const [f, contenu] of fabriquer()) {
    const chemin = join(SITE, f);
    if (existsSync(chemin) && readFileSync(chemin, "utf8") === contenu) continue;
    retard++;
    console.log(verifier ? "à mettre à jour :" : "écrit :", f);
    if (!verifier) { mkdirSync(dirname(chemin), { recursive: true }); writeFileSync(chemin, contenu); }
  }
  if (verifier && retard) process.exit(1);
  if (!retard) console.log(`${PAGES.length} pages à jour.`);
}

export { METIERS };
