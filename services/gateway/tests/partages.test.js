// Pages partagées par un lien (ADR-0101) : contenu illisible pour la passerelle, gestion, durée, quotas, retrait.
import assert from "node:assert/strict";
import { test } from "node:test";
import { connexion, retirerPartage } from "../api/_lib/admin.js";
import { signerEssai } from "../api/_lib/jetons.js";
import { StockageFerme } from "../api/_lib/compteurs.js";
import { arreter, creer, idValide, lire, modifier } from "../api/_lib/partages.js";

const T0 = 1_796_000_000;
const SECRET = "s".repeat(40);
const ENV = { PASSERELLE_SECRET: SECRET, ESSAI_PARTAGES_PAR_JOUR: "3" };
const CHIFFRE = "A".repeat(60);
const jeton = signerEssai(SECRET, "3f1c2b9e-1d2c-4a5b-8c6d-112233445566", T0, 7);

function memoire() {
  const m = new Map();
  let lectures = 0;
  return { m, lectures: () => lectures, async lire(k) { lectures += 1; return m.get(k) ?? null; }, async ecrire(k, v) { m.set(k, v); } };
}
const ctx = (store, maintenant = T0, env = ENV) => ({ env, store, maintenant });
const req = (methode, id, corps, entetes = {}) =>
  new Request(`https://p.exemple/v1/partages${id ? `/${id}` : ""}`, {
    method: methode, ...(corps ? { body: JSON.stringify(corps) } : {}), headers: { authorization: `Bearer ${jeton}`, ...entetes },
  });
const nouveau = async (store, corps = { contenu: CHIFFRE, jours: 7 }) => (await creer(req("POST", "", corps), ctx(store))).json();

test("création puis lecture publique : contenu rendu tel quel, fin annoncée, lecture permise à une autre page", async () => {
  const store = memoire();
  const p = await nouveau(store);
  assert.match(p.id, /^[A-Za-z0-9_-]{22}$/);
  assert.equal(p.fin, T0 + 7 * 86400);
  const r = await lire(new Request(`https://p.exemple/v1/partages/${p.id}`), ctx(store));
  assert.deepEqual(await r.json(), { contenu: CHIFFRE, fin: p.fin });
  assert.equal(r.headers.get("access-control-allow-origin"), "*");
  assert.match(r.headers.get("vercel-cdn-cache-control"), /max-age=60/);
  assert.equal(JSON.stringify([...store.m]).includes(p.gestion), false); // la clé de gestion n'est pas gardée
});

test("sans jeton : refus ; durée bornée pendant l'essai ; quota du jour ; page trop lourde ou vide", async () => {
  const store = memoire();
  assert.equal((await creer(req("POST", "", { contenu: CHIFFRE }, { authorization: "" }), ctx(store))).status, 401);
  assert.equal((await nouveau(store, { contenu: CHIFFRE, jours: 365 })).fin, T0 + 30 * 86400);
  assert.equal((await creer(req("POST", "", { contenu: "<html>" }), ctx(store))).status, 400);
  assert.equal((await creer(req("POST", "", { contenu: CHIFFRE }), ctx(store, T0, { ...ENV, PARTAGE_MAX_CARACTERES: "50" }))).status, 413);
  await nouveau(store);
  await nouveau(store);
  const r = await creer(req("POST", "", { contenu: CHIFFRE }), ctx(store));
  assert.equal(r.status, 429);
  assert.match((await r.json()).error.message, /Quota du jour atteint \(3 liens/);
});

test("mise à jour : même lien, nouveau contenu ; jamais sans la clé de gestion", async () => {
  const store = memoire();
  const p = await nouveau(store);
  const neuf = "B".repeat(60);
  assert.equal((await modifier(req("PUT", p.id, { contenu: neuf }), ctx(store))).status, 404);
  assert.equal((await modifier(req("PUT", p.id, { contenu: neuf }, { "x-ragoria-gestion": "x".repeat(43) }), ctx(store))).status, 404);
  const r = await modifier(req("PUT", p.id, { contenu: neuf }, { "x-ragoria-gestion": p.gestion }), ctx(store, T0 + 86400));
  assert.deepEqual(await r.json(), { fin: p.fin }); // la fin ne bouge pas si elle n'est pas demandée
  const plus = await modifier(req("PUT", p.id, { jours: 30 }, { "x-ragoria-gestion": p.gestion }), ctx(store, T0 + 86400));
  assert.deepEqual(await plus.json(), { fin: T0 + 31 * 86400 });
  assert.equal((await (await lire(req("GET", p.id), ctx(store))).json()).contenu, neuf);
});

test("arrêt : contenu effacé, possible même quand l'essai est terminé ; plus de mise à jour ensuite", async () => {
  const store = memoire();
  const p = await nouveau(store);
  assert.equal((await arreter(req("DELETE", p.id), ctx(store))).status, 404);
  const r = await arreter(req("DELETE", p.id, undefined, { authorization: "", "x-ragoria-gestion": p.gestion }), ctx(store, T0 + 90 * 86400));
  assert.equal(r.status, 204);
  assert.equal(JSON.stringify([...store.m]).includes(CHIFFRE), false);
  const lu = await lire(req("GET", p.id), ctx(store));
  assert.equal(lu.status, 410);
  assert.equal(lu.headers.get("access-control-allow-origin"), "*");
  assert.equal((await modifier(req("PUT", p.id, { contenu: CHIFFRE }, { "x-ragoria-gestion": p.gestion }), ctx(store))).status, 410);
});

test("après la fin : le lien ne s'ouvre plus et le contenu est effacé", async () => {
  const store = memoire();
  const p = await nouveau(store);
  const r = await lire(req("GET", p.id), ctx(store, p.fin));
  assert.equal((await r.json()).error.code, "fin");
  assert.equal(JSON.stringify([...store.m]).includes(CHIFFRE), false);
});

test("identifiant inventé : refusé sans lire l'espace de stockage", async () => {
  const store = memoire();
  assert.equal((await lire(req("GET", "A".repeat(22)), ctx(store))).status, 404);
  assert.equal((await lire(req("GET", "..%2Fconfig%2Ffournisseurs"), ctx(store))).status, 404);
  assert.equal(store.lectures(), 0);
  assert.equal(idValide("", "A".repeat(22)), false);
});

test("espace de stockage en panne : le lien n'est pas annoncé", async () => {
  const store = { ...memoire(), async ecrire(k) { return !k.startsWith("partages/"); } };
  assert.equal((await creer(req("POST", "", { contenu: CHIFFRE }), ctx(store))).status, 503);
});

test("stockage suspendu : un lien valable n'est ni « inconnu » ni « arrêté », et revient ensuite", async () => {
  const store = memoire();
  const p = await nouveau(store);
  const ferme = { async lire(_, { sur } = {}) { if (sur) throw new StockageFerme("403"); return null; }, async ecrire() { return false; } };
  const lu = await lire(req("GET", p.id), ctx(ferme));
  assert.equal(lu.status, 503);
  assert.equal(lu.headers.get("access-control-allow-origin"), "*");
  assert.equal((await lu.json()).error.code, "indisponible"); // l'application ne note pas ce lien comme arrêté
  const maj = await modifier(req("PUT", p.id, { contenu: CHIFFRE }, { "x-ragoria-gestion": p.gestion }), ctx(ferme));
  assert.equal(maj.status, 503);
  assert.match((await maj.json()).error.message, /restent valables/);
  assert.equal((await arreter(req("DELETE", p.id, undefined, { "x-ragoria-gestion": p.gestion }), ctx(ferme))).status, 503);
  assert.equal((await creer(req("POST", "", { contenu: CHIFFRE }), ctx(ferme))).status, 503);
  assert.equal((await lire(req("GET", p.id), ctx(store))).status, 200);
});

test("retrait par Archivexa : session exigée, lien entier accepté, page arrêtée", async () => {
  const store = memoire();
  const env = { ...ENV, ADMIN_MOT_DE_PASSE: "un-mot-de-passe-solide" };
  const p = await nouveau(store);
  const admin = (corps, entetes = {}) =>
    new Request("https://p.exemple/api/admin/partages", { method: "POST", body: JSON.stringify(corps), headers: entetes });
  const lien = `https://ragoria-partage.vercel.app/${p.id}#4Nq8yUCkGzVbYmZ2pXwT3a`;
  assert.equal((await retirerPartage(admin({ lien }), ctx(store, T0, env))).status, 401);
  const s = await connexion(admin({ mot_de_passe: "un-mot-de-passe-solide" }), ctx(store, T0, env));
  const entetes = { cookie: s.headers.get("set-cookie").split(";")[0], "x-ragoria-admin": "1" };
  assert.equal((await retirerPartage(admin({ lien: "https://ailleurs.exemple/" }, entetes), ctx(store, T0, env))).status, 404);
  assert.equal((await retirerPartage(admin({ lien }, entetes), ctx(store, T0, env))).status, 200);
  assert.equal((await (await lire(req("GET", p.id), ctx(store))).json()).error.code, "retire");
});

test("offre gratuite de Vercel : douze fonctions au plus ; l'administration n'en utilise qu'une", async () => {
  const { readdirSync } = await import("node:fs");
  const fonctions = readdirSync(new URL("../api", import.meta.url), { recursive: true }).filter((f) => f.endsWith(".js") && !f.startsWith("_lib"));
  assert.ok(fonctions.length <= 12, fonctions.join(", "));
  const admin = await import("../api/admin/[action].js");
  const appel = (action, methode) => admin[methode](new Request(`https://p.exemple/api/admin/${action}`, { method: methode }));
  assert.equal((await appel("inconnue", "GET")).status, 404);
  assert.equal((await appel("constructor", "GET")).status, 404);
  assert.equal((await appel("session", "GET")).status, 404);
  assert.equal((await appel("session", "DELETE")).status, 200);
  assert.ok((await appel("fournisseurs", "GET")).status >= 400); // fermé sans session
});

test("adresse réécrite par Vercel : l'identifiant passe aussi en paramètre", async () => {
  const store = memoire();
  const p = await nouveau(store);
  const r = await lire(new Request(`https://p.exemple/api/v1/partages?id=${p.id}`), ctx(store));
  assert.equal((await r.json()).contenu, CHIFFRE);
});
