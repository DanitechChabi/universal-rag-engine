// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Dossi, l'assistante du site (ADR-0139) : ce qu'elle comprend, le prix qu'elle donne, le devis qu'elle prépare, et son dessin.
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { dirname, join } from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";
import vm from "node:vm";
import { PRENOM } from "../../tools/site/gabarit.mjs";
import { PRIX } from "../../tools/site/tarifs.mjs";

const SITE = join(dirname(fileURLToPath(import.meta.url)), "..");
const lire = (f) => readFileSync(join(SITE, f), "utf8");
const w = {};
w.window = w;
for (const f of ["conseil.js", "dossi.js"]) vm.runInNewContext(lire(f), w);
const C = w.RagoriaConseil, D = w.RagoriaDossi;
const simple = (s) => s.replace(/[\u00a0\u202f]/g, " ");

test("elle reconnaît une question de prix avec un nombre de personnes, en chiffres ou en lettres", () => {
  for (const [q, n, mois] of [
    ["Nous sommes 12, combien ça coûte ?", 12, 0], ["combien pour 5 personnes pendant 6 mois", 5, 6], ["prix pour une équipe de vingt", 20, 0], ["on est une dizaine, quel est le tarif ?", 10, 0],
    ["Combien coûte une licence pour 3 avocats pour un an", 3, 12], ["devis pour quatre-vingts personnes", 80, 0], ["nous sommes vingt-cinq agents, quel budget", 25, 0], ["prix pour cent vingt utilisateurs", 120, 0],
    ["on est deux, ça fait combien par an", 2, 12], ["Le prix pour 1 personne", 1, 0], ["Combien pour 2 ans et 15 utilisateurs ?", 15, 12], ["How much for 7 people for a year?", 7, 12], ["a quote for twenty-five users", 25, 0], ["we are 4, what is the price", 4, 0],
  ]) assert.deepEqual({ ...C.comprendre(q) }, { n, mois }, q);
});

test("elle reconnaît qu'on lui demande conseil", () => {
  for (const q of ["Quelle formule pour moi ?", "conseillez-moi", "que me conseillez-vous ?", "comment choisir la bonne formule", "Which plan for me?", "which plan is right for me"]) assert.equal(C.comprendre(q)?.choix, true, q);
  assert.equal(C.comprendre("quel forfait pour un cabinet de 6 notaires").n, 6);
});

test("le reste, elle le laisse aux réponses du site : un nombre de pages n'est pas un nombre de personnes", () => {
  for (const q of ["Combien ça coûte ?", "Prix pour 10 000 documents ?", "Peut-il lire 500 pages ?", "Nous avons 12 dossiers, est-ce possible ?", "j’ai 16 Go de mémoire, combien ça coûte", "Faut-il une licence par personne ?", "Peut-on ne prendre qu’un mois ?", "Combien de personnes peuvent l’utiliser ?", "prix pour une école", "", "???"])
    assert.equal(C.comprendre(q), null, q);
});

test("le prix est celui de la page Tarifs, au franc près", () => {
  const r = { metier: "notaires-avocats", n: 4, ou: ["papier", "partage"], sort: "non", mois: 12 };
  const t = simple(C.texte(r, "fr", PRIX));
  assert.ok(t.includes("48 000 FCFA par mois") && t.includes("576 000 FCFA pour 12 mois"), t);
  for (const l of ["index.html", "en/index.html"]) assert.equal(lire(l).match(/id="aide"[^>]* data-prix="(\d+)"/)[1], String(PRIX));
  for (let n = 1; n <= 1000; n += 37) for (const mois of [1, 3, 6, 12]) assert.ok(simple(C.message({ metier: "", n, ou: [], sort: "", mois }, "fr", PRIX)).includes(`${simple((PRIX * n * mois).toLocaleString("fr-FR"))} FCFA`), `${n} × ${mois}`);
});

test("le devis dit tout ce que l'équipe doit savoir, une ligne par information, dans les deux langues", () => {
  const r = { metier: "notaires-avocats", n: 4, ou: ["papier", "partage"], sort: "non", mois: 12 };
  assert.equal(C.message(r, "fr", PRIX), "Bonjour, nous voulons Ragoria pour 4 personnes, pendant 12 mois, soit 576 000 FCFA. Combien coûterait l’installation sur notre serveur ?\nMétier : Notaire, avocat.\nNos documents : encore sur papier, dans un dossier partagé.\nRien ne doit sortir de chez nous.\nCombien coûterait la numérisation de nos papiers ?");
  assert.equal(C.message({ metier: "autre", n: 1, ou: ["nuage"], sort: "?", mois: 3 }, "fr", PRIX), "Bonjour, je voudrais Ragoria pour une personne, pendant 3 mois, soit 36 000 FCFA.\nMes documents : dans Google Drive, OneDrive ou SharePoint.");
  assert.equal(C.message(r, "en", PRIX).split("\n").length, 5);
});

test("ses conseils suivent les réponses, et ne cachent pas ce qui coûte en plus", () => {
  const c = (r) => simple(C.points({ mois: 12, metier: "", sort: "", ou: [], ...r }, "fr", PRIX).join(" "));
  assert.match(c({ n: 1, ou: ["nuage"] }), /avec la formule à 12 000 FCFA, pas avec le forfait gratuit/);
  assert.match(c({ n: 3, ou: ["papier"] }), /moins bien l’écriture à la main/);
  assert.match(c({ n: 3, ou: ["ged"] }), /M-Files est annoncé pour bientôt/);
  assert.match(c({ n: 3, sort: "non" }), /Rien ne sort.*16 Go/);
  for (const T of Object.values(C.textes)) for (const t of [T.soit, T.unMois]) assert.match(t, /sur devis|by quote/);
  for (const n of [1, 2, 8, 300]) for (const ou of [["ordi"], ["papier", "nuage", "ged"]]) assert.ok(C.points({ n, ou, sort: "non", mois: 12 }, "fr", PRIX).length <= 4);
});

test("mêmes questions et mêmes choix dans les deux langues ; chaque métier a sa page", () => {
  const { fr, en } = C.textes;
  assert.deepEqual(Object.keys(fr), Object.keys(en));
  for (const k of ["metiers", "ou", "sort", "points"]) assert.deepEqual(Object.keys(fr[k]), Object.keys(en[k]), k);
  for (const m of C.metiers) assert.ok(fr.metiers[m] && readdirSync(join(SITE, m)).includes("index.html") && readdirSync(join(SITE, "en", m)).includes("index.html"), m);
});

test("son dessin : complet dans chaque geste, sans identifiant partagé, et la même image fixe sur chaque page", () => {
  const vus = new Set();
  for (const geste of D.gestes) {
    const s = D.dessin({ geste, langue: "fr", nom: PRENOM });
    assert.ok(!/NaN|undefined|Infinity/.test(s), geste);
    for (const part of ["derriere", "devant", "tete", "traits", "feuille", "trait", "m1", "m2", "m3", "m4", "p1", "p2", "sourcils"]) assert.equal(s.split(`data-d="${part}"`).length, 2, `${geste} ${part}`);
    for (const [, id] of s.matchAll(/ id="([^"]+)"/g)) { assert.ok(!vus.has(id), id); vus.add(id); }
    assert.ok(s.includes(`>${PRENOM}</text>`) && s.includes(">IA</text>"), "le badge dit son nom, et que c'est une IA");
  }
  assert.ok(D.dessin({ langue: "en" }).includes(">AI</text>"));
  const fixe = lire("dossi.svg");
  assert.ok(fixe.startsWith("<svg") && fixe.length < 9000 && !fixe.includes("data-d"), String(fixe.length));
});

test("sa voix dit les nombres comme on les dit", () => {
  assert.equal(D.oral("**12 000 FCFA** par mois, 16 Go, sous 24 h, 20 $", "fr"), "12000 francs CFA par mois, 16 gigas, sous 24 heures, 20 dollars");
  assert.equal(D.oral("FCFA 12,000 per month, 16 GB", "en").includes("gigabytes"), true);
  assert.equal(D.voix("fr"), null, "sans voix dans cette langue, pas de haut-parleur");
});

test("elle se présente comme une IA partout où elle parle", () => {
  for (const p of ["index.html", "assistance/index.html", "tarifs/index.html"]) assert.match(lire(p), new RegExp(`${PRENOM}, (?:notre|l’)[ ]?assistante IA`), p);
  for (const p of ["en/index.html", "en/assistance/index.html", "en/tarifs/index.html"]) assert.match(lire(p), new RegExp(`${PRENOM}, (?:our|the) AI assistant`), p);
  assert.match(lire("confidentialite/index.html"), /Dossi est une IA, et son badge le dit/);
});

test("aucun pictogramme ne pointe vers une autre page : il resterait invisible", () => {
  for (const f of readdirSync(SITE, { recursive: true }).filter((x) => x.endsWith(".html") && !x.includes("node_modules"))) assert.ok(!/<use href="[^#]/.test(lire(f)), f);
});
