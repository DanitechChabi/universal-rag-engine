// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Règles d'écriture du site, tirées de « Signs of AI writing » (Wikipédia, page relue le 22 décembre 2026).
// Un texte qui les enfreint fait échouer les essais, avec la page et la phrase en cause.
import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import { dirname, join, relative } from "node:path";
import { fileURLToPath } from "node:url";
import { test } from "node:test";
import { PAYS } from "../api/_prospects.js";

const SITE = join(dirname(fileURLToPath(import.meta.url)), "..");
const pages = readdirSync(SITE, { recursive: true })
  .filter((f) => f.endsWith(".html") && !f.includes("node_modules"))
  .map((f) => {
    const html = readFileSync(join(SITE, f), "utf8");
    return { nom: relative(".", f), html, anglais: f.startsWith("en"), ...lire(html) };
  });

function decoder(t) {
  return t.replace(/&#x27;/g, "'").replace(/&nbsp;/g, " ").replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&amp;/g, "&");
}

function lire(html) {
  const corps = html
    .slice(html.indexOf("<body"))
    .replace(/<(script|style|svg|pre|code)\b[\s\S]*?<\/\1>/g, " ")
    .replace(/<!--[\s\S]*?-->/g, "");
  const nu = (t) => decoder(t.replace(/<\/?(span|b|a|strong|em|small|sup)\b[^>]*>/g, "").replace(/<[^>]+>/g, "\n"));
  const principal = corps.match(/<main[\s\S]*<\/main>/)?.[0] ?? corps;
  const meta = decoder(html.match(/<meta name="description" content="([^"]*)"/)?.[1] ?? "");
  const lignes = (t) => nu(t).split("\n").map((l) => l.replace(/\s+/g, " ").trim()).filter(Boolean);
  return { textes: [...lignes(corps), meta], principal: lignes(principal), meta };
}

function refuser(motif, choix = () => true) {
  const fautes = pages.filter(choix).flatMap((p) => p.textes.filter((t) => motif.test(t)).map((t) => `${p.nom} : ${t}`));
  assert.deepEqual(fautes, []);
}

test("ponctuation : ni tiret cadratin, ni point d'exclamation, ni emoji", () => {
  refuser(/—|!|\p{Emoji_Presentation}/u);
});

test("apostrophes : une seule forme sur tout le site", () => {
  refuser(/\p{L}'\p{L}/u);
});

test("textes affichés par les scripts : mêmes règles de ponctuation", () => {
  const fautes = [];
  for (const f of ["app.js", "menu.js", "avis.js", "essai.js", "essai-fr.js", "essai-en.js", "votre.js", "download.js", "installer.js", "acheter/acheter.js"])
    // Les règles de l'application, recopiées dans votre.js, servent à comparer : rien n'en est montré tel quel.
    for (const ligne of readFileSync(join(SITE, f), "utf8").split("\n").filter((l) => !/^\s*(\/\/|\*|\/\*|var REGLES = )/.test(l)))
      for (const [, texte] of ligne.matchAll(/"((?:[^"\\]|\\.)*)"/g)) if (/\p{L}'\p{L}|—|\p{L} ?!(\s|$)/u.test(texte)) fautes.push(`${f} : ${texte}`);
  assert.deepEqual(fautes, []);
});

test("pas de fausse opposition (« pas X, mais Y », « plutôt que »)", () => {
  refuser(/plutôt que|non seulement|pas seulement|ce n’est pas .*, c’est/i, (p) => !p.anglais);
  refuser(/instead of|rather than|not (only|just)|isn’t just|it’s not .*, it’s/i, (p) => p.anglais);
});

test("pas de vocabulaire de réclame ni de mots usés par les IA", () => {
  refuser(
    /\b(crucial|véritable|incontournable|révolution|puissant|fluide|n’hésitez|tirer parti|plonge[rz]|libére[rz]|optimise[rz]|en un clin d’œil|fini l|enfin interrogeable|fait le reste|éprouvé|clé en main)/i,
    (p) => !p.anglais,
  );
  refuser(
    /\b(crucial|pivotal|seamless|robust|powerful|unlock|leverage|delve|showcase|foster|enhance|streamline|effortless|testament|does the rest|proven,|finally searchable)/i,
    (p) => p.anglais,
  );
});

test("descriptions : une par page, écrites à la main", () => {
  const vues = new Map();
  for (const p of pages) {
    assert.ok(p.meta.length >= 50 && p.meta.length <= 200, `${p.nom} : description de ${p.meta.length} signes`);
    assert.ok(!vues.has(p.meta), `${p.nom} et ${vues.get(p.meta)} ont la même description`);
    vues.set(p.meta, p.nom);
    assert.doesNotMatch(p.meta, /\b(google|notion|onedrive|sharepoint|microsoft)\b/, `${p.nom} : nom de marque sans majuscule`);
  }
});

test("aucune phrase longue recopiée sur plus de deux pages", () => {
  // Communs par choix : l'appel à la démonstration, l'avertissement sous la carte d'essai, la question posée en bas de page.
  const commune = /La démo en ligne contient|The online demo contains|^Exemple avec des documents fictifs|^An example with fictional documents|^Quel mot ou quel passage|^Which word or passage|^Anonyme : |^Anonymous: /;
  const vues = new Map();
  for (const p of pages)
    for (const t of new Set(p.principal.flatMap((l) => l.split(/(?<=[.?])\s+/))))
      if (t.split(" ").length >= 9 && !commune.test(t)) vues.set(t, [...(vues.get(t) ?? []), p.nom]);
  assert.deepEqual([...vues].filter(([, ou]) => ou.length > 2), []);
});

test("rythme : des phrases courtes et des longues", () => {
  // Avant la réécriture : 5,1 mots d'écart en français et 4,8 en anglais. Après : 6,2 et 5,8.
  for (const p of pages.filter((p) => /^(en\/)?index\.html$/.test(p.nom))) {
    const mots = p.principal.filter((l) => /[.?]$/.test(l)).flatMap((l) => l.split(/(?<=[.?])\s+/)).map((t) => t.split(" ").length);
    const moyenne = mots.reduce((a, b) => a + b, 0) / mots.length;
    const ecart = Math.sqrt(mots.reduce((a, b) => a + (b - moyenne) ** 2, 0) / mots.length);
    assert.ok(ecart >= 5.5, `${p.nom} : écart de ${ecart.toFixed(1)} mots seulement, le rythme est trop régulier`);
  }
});

test("titres : un seul h1, aucun niveau sauté", () => {
  for (const p of pages) {
    const niveaux = [...p.html.slice(p.html.indexOf("<main"), p.html.indexOf("</main>")).matchAll(/<h([1-6])\b/g)].map((m) => +m[1]);
    assert.equal(niveaux.filter((n) => n === 1).length, 1, p.nom);
    niveaux.reduce((avant, n) => (assert.ok(n <= avant + 1, `${p.nom} : h${avant} suivi de h${n}`), n), 0);
  }
});

test("formulaire : chaque pays proposé est accepté par le serveur", () => {
  for (const p of pages.filter((p) => p.html.includes('name="pays"'))) {
    const liste = p.html.match(/<select[^>]*name="pays"[\s\S]*?<\/select>/)[0];
    const valeurs = [...liste.matchAll(/<option(?: value="([^"]*)")?[^>]*>([^<]*)/g)].map((m) => m[1] ?? m[2]).filter(Boolean);
    assert.ok(valeurs.length > 5, p.nom);
    assert.deepEqual(valeurs.filter((v) => !PAYS.includes(v)), [], p.nom);
  }
});
