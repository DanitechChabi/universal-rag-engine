// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// « Cette page est-elle claire ? » (ADR-0124) : anonyme, borné, complété par la phrase, lisible par le seul porteur du projet.
import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";
import { fiches, fins, panne, repondre } from "./faux-stockage.mjs";

globalThis.fetch = async (url, init = {}) => repondre(url, init) ?? assert.fail(`appel inattendu : ${url}`);
process.env.PROSPECTS_PASSWORD = "mot-de-passe-essai";
const { GET, POST } = await import("../api/avis.js");
const { rouvrir } = await import("../api/_stockage.js");

const envoyer = (corps, ip = "203.0.113.7") => POST(new Request("https://ragoria.vercel.app/api/avis", {
  method: "POST", headers: { "content-type": "application/json", "x-forwarded-for": ip }, body: typeof corps === "string" ? corps : JSON.stringify(corps),
}));
const AVIS = { page: "/notaires-avocats/", clair: false, depuis_ms: 9000 };
const gardes = () => [...fiches].filter(([k]) => k.startsWith("avis/fiches/")).map(([, v]) => v);

beforeEach(() => { fiches.clear(); fins.clear(); panne.active = false; rouvrir(); });

test("un clic suffit, et rien n'identifie la personne", async () => {
  assert.equal((await envoyer({ ...AVIS, clair: true, nom: "Awa", email: "awa@example.org" })).status, 201);
  const [f] = gardes();
  assert.deepEqual(Object.keys(f).sort(), ["clair", "date", "id", "page", "texte"]);
  assert.ok(![...fiches].some(([k, v]) => JSON.stringify([k, v]).includes("203.0.113.7")), "l'adresse IP n'est jamais gardée en clair");
  for (const [cle, fin] of fins) assert.ok(fin > Date.now() / 1000 && fin < Date.now() / 1000 + (cle.startsWith("avis/fiches/") ? 366 : 2.1) * 86400, `${cle} a une fin`);
});

test("la phrase complète la même fiche, une seule fois", async () => {
  const { id } = await (await envoyer(AVIS)).json();
  const r = await envoyer({ ...AVIS, suite: id, texte: "  Je ne sais pas ce que veut dire\n« convention ».  " });
  assert.equal((await r.json()).id, id);
  assert.deepEqual(gardes().map((f) => f.texte), ["Je ne sais pas ce que veut dire « convention »."]);
  await envoyer({ ...AVIS, suite: id, texte: "Autre chose" });
  assert.equal(gardes().length, 2, "une fiche déjà complète n'est pas réécrite");
  await envoyer({ ...AVIS, page: "/securite/", suite: id, texte: "Autre page" });
  assert.equal(gardes().length, 3);
});

test("demandes refusées : robot, page inconnue, formes inattendues, trop long", async () => {
  for (const mauvais of [{ ...AVIS, site: "http://pub" }, { ...AVIS, depuis_ms: 200 }, { ...AVIS, page: "https://ailleurs.example/" }, { ...AVIS, page: "/../x/" },
    { ...AVIS, page: "/<script>/" }, { ...AVIS, clair: "oui" }, { ...AVIS, texte: { a: 1 } }, { ...AVIS, suite: "prospects/x" }, null, "pas du json"])
    assert.equal((await envoyer(mauvais)).status, 400, JSON.stringify(mauvais));
  assert.equal(gardes().length, 0);
  await envoyer({ ...AVIS, texte: "a".repeat(3000) });
  assert.equal(gardes()[0].texte.length, 500);
});

test("envois en série arrêtés, pour cette connexion seulement", async () => {
  for (let i = 0; i < 12; i++) assert.equal((await envoyer(AVIS)).status, 201);
  assert.equal((await envoyer(AVIS)).status, 429);
  assert.equal((await envoyer(AVIS, "198.51.100.4")).status, 201);
});

test("stockage en panne : la personne le sait", async () => {
  panne.active = true;
  const journal = console.error; console.error = () => {};
  try { assert.equal((await envoyer(AVIS)).status, 503); } finally { console.error = journal; }
});

test("export réservé, sans formule exécutée à l'ouverture", async () => {
  await envoyer({ ...AVIS, texte: '=HYPERLINK("http://x")' });
  const lire = (mdp) => GET(new Request("https://ragoria.vercel.app/api/avis", { headers: mdp ? { authorization: `Basic ${btoa(`admin:${mdp}`)}` } : {} }));
  assert.equal((await lire()).status, 401);
  assert.equal((await lire("faux")).status, 401);
  const csv = await (await lire("mot-de-passe-essai")).text();
  assert.match(csv, /date;page;clair;texte;id/);
  assert.match(csv, /pas tout à fait;"'=HYPERLINK/);
  delete process.env.PROSPECTS_PASSWORD;
  assert.equal((await lire("mot-de-passe-essai")).status, 404);
  process.env.PROSPECTS_PASSWORD = "mot-de-passe-essai";
});
