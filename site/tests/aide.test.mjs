// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// L'assistant du site (ADR-0135) : il ne dit que ce que le site dit, montre où, et se tait quand il ne sait pas.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";
import { controler, GET, masquer, repondre } from "../api/aide.js";
import { chercher, phraseDe } from "../api/_recherche.js";
import { SAVOIR } from "../api/_savoir.js";

const SITE = join(dirname(fileURLToPath(import.meta.url)), "..");
const page = (u) => readFileSync(join(SITE, u.split("#")[0].slice(1), "index.html"), "utf8");
const net = (s) => s.replace(/<(svg|script|style)[\s\S]*?<\/\1>/g, "").replace(/<[^>]+>/g, "").replace(/&nbsp;|[\u00a0\u202f]/g, " ").replace(/&amp;/g, "&").replace(/&#39;/g, "'").replace(/&quot;/g, '"').replace(/\s+/g, " ");

process.env.VERCEL_OIDC_TOKEN = "identite-d-essai";
/** Appelle la fonction du site, avec une fausse passerelle qui répond `dit`. */
async function appeler(corps, dit, { entetes = {}, statut = 200 } = {}) {
  const envois = [];
  const fetchFn = async (url, o) => { envois.push({ url, corps: JSON.parse(o.body), entetes: o.headers }); return Response.json(typeof dit === "string" ? { choices: [{ message: { content: dit } }] } : dit, { status: statut }); };
  const r = await repondre(new Request("https://ragoria.exemple/api/aide", { method: "POST", body: JSON.stringify(corps), headers: { "sec-fetch-site": "same-origin", "x-forwarded-for": "203.0.113.7", ...entetes } }), { fetchFn });
  return { statut: r.status, j: await r.json(), envois };
}

test("le savoir vient des pages publiées, sans les exemples fictifs", () => {
  for (const langue of ["fr", "en"]) {
    assert.ok(SAVOIR[langue].length > 150);
    const tout = JSON.stringify(SAVOIR[langue]);
    for (const fictif of ["Kora Informatique", "Lagune Bureautique", "Caisse Horizon", "Établissements Koffi"]) assert.ok(!tout.includes(fictif), fictif);
    for (const p of SAVOIR[langue]) {
      const h = page(p.u), ancre = p.u.split("#")[1];
      if (ancre) assert.ok(h.includes(`id="${ancre}"`), p.u);
    }
  }
});

test("une phrase montrée au visiteur est vraiment sur la page", () => {
  let vues = 0;
  for (const langue of ["fr", "en"]) for (const p of SAVOIR[langue]) {
    const phrase = phraseDe(p, p.x.replace(/\u2009/g, " "), langue);
    if (!phrase) continue;
    assert.ok(net(page(p.u)).includes(phrase.replace(/\s+/g, " ")), `${p.u} : ${phrase}`);
    vues += 1;
  }
  assert.ok(vues > 300, `${vues} phrases`);
});

test("la recherche trouve la bonne page, même mal écrite", () => {
  const attendu = [["ça marche sans internet ?", /Internet/], ["combien coute le forfait particulier", /coûte|Particulier/], ["comment desinstaler ragoria", /désinstall/], ["les sauvegardes sont faites quand", /auvegardes/], ["est ce que mes collègues verront mes documents", /collègue/],
    ["peut on brancher notion avec le forfait gratuit", /forfait/]];
  for (const [q, motif] of attendu) assert.match(chercher(q, "fr")[0].p.h, motif, q);
  assert.match(chercher("how much does it cost", "en")[0].p.h, /cost/i);
  const suite = chercher("et sur Android ?", "fr", { avant: "comment installer l'application" });
  assert.ok(suite.slice(0, 4).some(({ p }) => /android/i.test(p.u + p.x)));
});

test("une réponse sans source, ou avec un nombre inventé, n'est pas montrée", () => {
  const e = [{ h: "Tarifs", x: "20 $ par mois, soit environ 12 000 FCFA." }, { h: "Essai", x: "7 jours d’essai gratuit." }];
  assert.deepEqual(controler("Ragoria coûte 20 $ par mois [1]. L’essai dure 7 jours [2].", e, "prix ?"), { texte: "Ragoria coûte 20 $ par mois. L’essai dure 7 jours.", cites: [1, 2] });
  assert.equal(controler("Ragoria coûte 12000 FCFA par mois. [1]", e, "").texte, "Ragoria coûte 12000 FCFA par mois.");
  assert.equal(controler("Ragoria coûte 15 $ par mois [1].", e, "prix ?"), null);
  assert.equal(controler("Ragoria coûte 20 $ par mois.", e, "prix ?"), null);
  assert.equal(controler("INCONNU", e, "météo ?"), null);
  assert.equal(controler("Voir https://pirate.exemple [1].", e, ""), null);
  assert.equal(controler("Oui [9].", e, ""), null);
  // Une citation ne suffit pas : l'extrait cité doit parler de la même chose.
  assert.equal(controler("Nos conseillers se déplacent gratuitement dans toute la région le samedi [1].", e, "vous venez ?"), null);
  assert.equal(controler("Ragoria coûte 20 $ par mois [1]. Nos conseillers se déplacent gratuitement le samedi [1].", e, "prix ?").texte, "Ragoria coûte 20 $ par mois.");
  assert.deepEqual(controler("L’essai gratuit dure 7 jours [1].", e, "essai ?").cites, [2], "la bonne source n'est pas rétablie");
});

test("question : la réponse arrive avec sa page et sa phrase ; rien de personnel ne part", async () => {
  const { j, envois } = await appeler({ action: "question", langue: "fr", question: "Combien coûte le forfait Particulier ? mon mail awa@exemple.bj, tel 01 53 00 00 00" }, "Le forfait Particulier coûte 20 $ par mois, environ 12 000 FCFA [1].");
  assert.equal(j.reponse, "Le forfait Particulier coûte 20 $ par mois, environ 12 000 FCFA.");
  assert.ok(j.sources[0].adresse.startsWith("/") && j.sources[0].phrase);
  const parti = JSON.stringify(envois[0]);
  assert.ok(!parti.includes("awa@exemple.bj") && !parti.includes("53 00 00 00") && !parti.includes("203.0.113.7"), parti.slice(0, 300));
  assert.match(envois[0].url, /\/v1\/aide\/question$/);
  assert.equal(masquer("le 12 000 FCFA et 2027"), "le 12 000 FCFA et 2027", "un prix est pris pour un numéro");
});

test("quand il ne sait pas, il le dit ; quand l'IA manque, aussi", async () => {
  assert.deepEqual((await appeler({ action: "question", question: "Quelle est la capitale du Bénin ?" }, "INCONNU")).j, { inconnu: true });
  const rien = await appeler({ action: "question", question: "xyzzy" }, "Oui [1].");
  assert.deepEqual([rien.j, rien.envois.length], [{ inconnu: true }, 0], "une question sans rapport a coûté un appel");
  assert.deepEqual((await appeler({ action: "question", question: "prix ?" }, {}, { statut: 429 })).j, { indisponible: "demain" });
  assert.deepEqual((await appeler({ action: "question", question: "prix ?" }, {}, { statut: 503 })).j, { indisponible: "instant" });
});

test("seules les pages de ce site peuvent s'en servir", async () => {
  for (const entetes of [{ "sec-fetch-site": "cross-site" }, { "sec-fetch-site": "none" }, { "sec-fetch-site": "", origin: "https://pirate.exemple" }, { "sec-fetch-site": "" }])
    assert.equal((await appeler({ action: "question", question: "prix ?" }, "x [1]", { entetes })).statut, 403, JSON.stringify(entetes));
});

test("une demande passe par la passerelle, sans le piège à robots ni ce que le visiteur n'a pas le droit de fixer", async () => {
  const d = { action: "demande", message: "Windows bloque l’installation", courriel: "awa@exemple.bj", depuis_ms: 9000, origine: "application", poste: "a".repeat(32) };
  const { statut, envois } = await appeler(d, { numero: "R-270101-ABCDE", jeton: "j", limite: "2027-01-02T00:00:00.000Z" });
  assert.equal(statut, 200);
  assert.deepEqual(envois[0].corps, { message: d.message, courriel: d.courriel });
  assert.equal((await appeler({ ...d, depuis_ms: 200 }, {})).statut, 400);
  assert.equal((await appeler({ ...d, site: "http://spam" }, {})).statut, 400);
  assert.equal((await appeler(d, { message: "Cette adresse semble incomplète.", champ: "courriel" }, { statut: 422 })).j.champ, "courriel");
  assert.equal((await appeler(d, {}, { statut: 500 })).statut, 503);
});

test("le banc d'essai de l'IA n'existe pas en ligne", async () => {
  for (const env of ["production", "", undefined]) {
    if (env === undefined) delete process.env.VERCEL_ENV; else process.env.VERCEL_ENV = env;
    assert.equal((await GET(new Request("https://ragoria.exemple/api/aide?essai=prix"))).status, 404);
  }
});
