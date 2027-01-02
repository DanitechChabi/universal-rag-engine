// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// La copie de sécurité (ADR-0149), de bout en bout : la passerelle et le site, chacun avec son rangement. Ce qui compte n'est pas
// de copier, c'est de pouvoir tout remettre le jour où tout a disparu.
import assert from "node:assert/strict";
import { createECDH, generateKeyPairSync, randomBytes, sign } from "node:crypto";
import { test } from "node:test";
import { cleBoutique } from "../../../site/api/_boutique.js";
import { rouvrir } from "../../../site/api/_stockage.js";
import { repondre as site } from "../../../site/api/prospects.js";
import { fiches, fins, panne, repondre as stockageDuSite } from "../../../site/tests/faux-stockage.mjs";
import { connexion } from "../api/_lib/admin.js";
import { abonner } from "../api/_lib/alertes.js";
import { coffre } from "../api/_lib/coffre.js";
import { copie, rappelerCopie } from "../api/_lib/copie.js";
import { demandes } from "../api/_lib/equipe.js";
import { lecteurIdentite } from "../api/_lib/identite.js";
import { ouvrir } from "../api/_lib/sceau.js";
import { memoire } from "./memoire.js";

globalThis.fetch = async (url, init) => stockageDuSite(url, init) ?? assert.fail(`appel inattendu : ${url}`);

const JOUR = 86400, T0 = Math.floor(Date.now() / 1000) + 2, iso = (t) => new Date(t * 1000).toISOString();
const ENV = { PASSERELLE_SECRET: "s".repeat(40), ADMIN_MOT_DE_PASSE: "un-mot-de-passe-solide" };
const PHRASE = "tomate pirogue clavier baobab rivage cuivre lampe";
const VISITEUR = (n, t = T0 - JOUR) => ({ id: `v${n}`, nom: `Awa ${n}`, email: `awa${n}@exemple.bj`, date: iso(t) });
const COMMANDE = { id: "270101-0123456789abcdef", statut: "payee", organisation: "Commune de Rivemar", email: "mairie@exemple.bj", cree: iso(T0 - 3 * JOUR), payee_a: iso(T0 - 2 * JOUR) };
const DEMANDE = (n) => ({ numero: `R-270101-AAAA${"BC"[n - 1]}`, nom: "Koffi", courriel: "koffi@exemple.bj", cree: iso(T0 - JOUR), etat: "recue", limite: iso(T0), echanges: [{ de: "client", le: iso(T0 - JOUR), texte: "Windows bloque" }], notes: [], avant: [] });

/** Une installation neuve : deux visiteurs, une commande payée, deux demandes, la clé des licences. */
async function monde() {
  const m = { maintenant: T0, store: memoire({ maintenant: () => m.maintenant }) };
  for (const x of [fiches, fins]) x.clear();
  panne.active = false;
  rouvrir();
  for (const n of [1, 2]) fiches.set(`prospects/v${n}`, VISITEUR(n));
  fiches.set(`boutique/commandes/${COMMANDE.id}`, COMMANDE);
  m.cle = (await cleBoutique()).publique;
  m.coffre = coffre(m.store, ENV);
  for (const n of [1, 2]) await m.coffre.ecrire(`demandes/R-270101-AAAA${"BC"[n - 1]}`, DEMANDE(n), { fin: T0 + 300 * JOUR });
  await m.store.ecrire("partages/p1", { contenu: "x" });
  await m.store.ecrire("config/fournisseurs", "secret");
  const versLeSite = (url, o) => (String(url).endsWith("/api/prospects")
    ? site(new Request(url, o), { reconnaitre: async (r) => (r.headers.get("authorization") === "Bearer jeton-de-vercel" ? "production" : null) })
    : assert.fail(`appel inattendu : ${url}`));
  const c = () => ({ env: ENV, store: m.store, maintenant: m.maintenant, fetchFn: versLeSite });
  m.appeler = async (corps, { cookie = m.cookie, entete = "1", faire = copie } = {}) => {
    const r = await faire(new Request("https://p.exemple/api/admin/copie", { method: corps ? "POST" : "GET", ...(corps ? { body: JSON.stringify(corps) } : {}), headers: { cookie: cookie || "", ...(entete ? { "x-ragoria-admin": entete } : {}) } }), c());
    return { statut: r.status, ...(await r.json()) };
  };
  m.entrer = async () => { m.cookie = (await connexion(new Request("https://p.exemple/x", { method: "POST", body: JSON.stringify({ mot_de_passe: ENV.ADMIN_MOT_DE_PASSE }) }), c())).headers.get("set-cookie").split(";")[0]; };
  await m.entrer();
  return m;
}

test("réservée à l'équipe, et un autre site ne peut pas la demander à sa place", async () => {
  const m = await monde();
  assert.equal((await m.appeler(null, { cookie: "x" })).statut, 401);
  assert.equal((await m.appeler({ geste: "copier", phrase: PHRASE }, { entete: "" })).statut, 403);
  assert.equal((await m.appeler({ geste: "autre" })).statut, 400);
});

test("dit ce qui serait perdu aujourd'hui, puis ce qui n'est pas encore dans la dernière copie", async () => {
  const m = await monde();
  assert.deepEqual(await m.appeler(), { statut: 200, derniere: null, attente: { visiteurs: 2, commandes: 1, cle: true, demandes: 2 } });
  assert.equal((await m.appeler({ geste: "copier", phrase: PHRASE })).fiches, 6);
  assert.deepEqual(await m.appeler(), { statut: 200, derniere: { date: iso(T0), fiches: 6 }, attente: { visiteurs: 0, commandes: 0, cle: false, demandes: 0 } });
  fiches.set("prospects/v3", VISITEUR(3, T0 + 60));
  assert.equal((await m.appeler()).attente.visiteurs, 1);
  panne.active = true;
  assert.equal((await m.appeler()).statut, 503);
});

test("le fichier est illisible sans la phrase, que personne ne garde ; les clés des fournisseurs n'y sont pas", async () => {
  const m = await monde();
  assert.equal((await m.appeler({ geste: "copier", phrase: "trop court" })).statut, 422);
  const { nom, copie: fichier } = await m.appeler({ geste: "copier", phrase: PHRASE });
  assert.equal(nom, `Ragoria copie ${iso(T0).slice(0, 10)}.txt`);
  assert.doesNotMatch(JSON.stringify(fichier), /exemple|Awa|Koffi|PRIVATE|secret/);
  assert.ok(!JSON.stringify([...m.store.m.entries()]).includes("pirogue"));
  // Recopiée d'un papier avec des majuscules, des accents ou des tirets, c'est la même phrase.
  const contenu = (await Promise.all(Object.values(fichier.parties).map((p) => ouvrir(p, "Tomate-Pirogue, CLAVIER baôbab  rivage cuivre lampe")))).flatMap((x) => x.fiches);
  assert.deepEqual(contenu.map((f) => f.cle).sort(), ["boutique/cle-licence", `boutique/commandes/${COMMANDE.id}`, "demandes/R-270101-AAAAB", "demandes/R-270101-AAAAC", "prospects/v1", "prospects/v2"]);
  assert.equal(await ouvrir(fichier.parties.site, "tomate pirogue clavier baobab rivage cuivre lampes"), null);
});

test("une phrase mal tapée ne ferme pas la copie pour toujours : elle est comparée à la précédente", async () => {
  const m = await monde();
  await m.appeler({ geste: "copier", phrase: PHRASE });
  const r = await m.appeler({ geste: "copier", phrase: `${PHRASE}s` });
  assert.deepEqual([r.statut, r.autre], [409, true]);
  assert.equal((await m.appeler({ geste: "copier", phrase: PHRASE.toUpperCase() })).statut, 200);
  assert.equal((await m.appeler({ geste: "copier", phrase: `${PHRASE}s`, nouvelle: true })).statut, 200);
});

test("tout a disparu : la copie remet les fiches, leur durée, et la clé que les applications connaissent", async () => {
  const m = await monde(), { copie: fichier } = await m.appeler({ geste: "copier", phrase: PHRASE });
  for (const x of [fiches, fins, m.store.m, m.store.fins]) x.clear();
  assert.notEqual((await cleBoutique()).publique, m.cle); // le site, à la première visite, en a tiré une neuve
  assert.equal((await m.appeler({ geste: "remettre", phrase: "une autre phrase tout aussi longue", copie: fichier })).statut, 422);
  assert.deepEqual(await m.appeler({ geste: "remettre", phrase: PHRASE, copie: fichier }), { statut: 200, remises: 6, date: iso(T0) });
  assert.equal((await cleBoutique()).publique, m.cle);
  assert.deepEqual(fiches.get("prospects/v1"), VISITEUR(1));
  assert.equal(fins.get("prospects/v1"), Math.floor((Date.parse(VISITEUR(1).date) + 3 * 365 * JOUR * 1000) / 1000));
  assert.equal(fins.get(`boutique/commandes/${COMMANDE.id}`), Math.floor(Date.parse(COMMANDE.payee_a) / 1000) + 3660 * JOUR);
  assert.equal(typeof m.store.m.get("demandes/R-270101-AAAAB"), "string"); // chiffrée de nouveau dans la base
  assert.deepEqual(await m.coffre.lire("demandes/R-270101-AAAAB"), DEMANDE(1));
  assert.equal(m.store.fins.get("demandes/R-270101-AAAAB").fin, T0 - JOUR + 365 * JOUR);
  assert.equal((await m.appeler({ geste: "remettre", phrase: PHRASE, copie: fichier })).remises, 0);
});

test("ce qui existe ne change pas ; une demande effacée ou une fiche périmée ne revient pas", async () => {
  const m = await monde();
  fiches.set("prospects/vieux", VISITEUR(9, T0 - 4 * 365 * JOUR));
  const { copie: fichier } = await m.appeler({ geste: "copier", phrase: PHRASE });
  await m.appeler({ numero: "R-270101-AAAAB", geste: "effacer" }, { faire: demandes });
  assert.ok(![...m.store.m.keys()].some((k) => k.startsWith("effacees/") && k.includes("AAAAB")), "le numéro effacé est resté lisible");
  await m.coffre.ecrire("demandes/R-270101-AAAAC", { ...DEMANDE(2), etat: "close" });
  fiches.delete("prospects/vieux");
  fiches.delete("prospects/v2");
  assert.equal((await m.appeler({ geste: "remettre", phrase: PHRASE, copie: fichier })).remises, 1);
  assert.equal(await m.coffre.lire("demandes/R-270101-AAAAB"), null);
  assert.equal((await m.coffre.lire("demandes/R-270101-AAAAC")).etat, "close");
  assert.ok(fiches.has("prospects/v2") && !fiches.has("prospects/vieux"));
});

test("un fichier touché, ou venu d'ailleurs, ne remet rien", async () => {
  const m = await monde(), { copie: fichier } = await m.appeler({ geste: "copier", phrase: PHRASE });
  const touche = structuredClone(fichier), c = touche.parties.passerelle.contenu;
  touche.parties.passerelle.contenu = `${c.slice(0, 20)}${c[20] === "A" ? "B" : "A"}${c.slice(21)}`;
  for (const faux of [touche, {}, null, { parties: { passerelle: { ...fichier.parties.passerelle, tours: 9e9 } } }]) assert.equal((await m.appeler({ geste: "remettre", phrase: PHRASE, copie: faux })).statut, 422);
});

test("le site ne donne sa part qu'à la passerelle en ligne, reconnue à sa signature", async () => {
  await monde();
  const { privateKey, publicKey } = generateKeyPairSync("rsa", { modulusLength: 2048 }), b64 = (o) => Buffer.from(JSON.stringify(o)).toString("base64url");
  const bon = { iss: "https://oidc.vercel.com/archivexa", aud: "https://vercel.com/archivexa", owner_id: "team_JaiynUp49wj9xbS1dMK1CcbT", project_id: "prj_sY4HlAd2fcfUJVfJIXLZqM2nFbki", environment: "production", nbf: T0 - 10, exp: T0 + 3600 };
  const jeton = (change) => { const t = `${b64({ alg: "RS256", kid: "k" })}.${b64({ ...bon, ...change })}`; return `${t}.${sign("sha256", Buffer.from(t), privateKey).toString("base64url")}`; };
  const fetchFn = async () => Response.json({ keys: [{ ...publicKey.export({ format: "jwk" }), kid: "k" }] });
  const demander = async (j, corps = { geste: "inventaire" }) => (await site(new Request("https://s.exemple/api/prospects", { method: "POST", body: JSON.stringify(corps), headers: j ? { authorization: `Bearer ${j}` } : {} }),
    { reconnaitre: lecteurIdentite({ projet: bon.project_id }), fetchFn, maintenant: T0 })).status;
  assert.equal(await demander(jeton()), 200);
  for (const faux of [null, "x", jeton({ environment: "preview" }), jeton({ project_id: "prj_ydCDR2azAS2dcb0SJXT4Zuh08KAx" }), jeton({ owner_id: "team_autre" }), jeton({ exp: T0 - 1 })]) assert.equal(await demander(faux), 404);
  for (const corps of [{}, { geste: "constructor" }, null]) assert.equal(await demander(jeton(), corps), 400);
});

test("trente jours sans copie : un rappel par mois, en journée, jamais la nuit", async () => {
  const m = await monde(), midi = Math.floor(T0 / JOUR) * JOUR + 11 * 3600 + 1200;
  await abonner(m.store, { adresse: "https://fcm.googleapis.com/x", cles: { p256dh: createECDH("prime256v1").generateKeys("base64url"), auth: randomBytes(16).toString("base64url") } }, T0);
  let partis = 0;
  const rappel = (t) => { m.maintenant = t; return rappelerCopie(ENV, m.store, { maintenant: t, fetchFn: async () => { partis += 1; return new Response(null, { status: 201 }); } }); };
  await rappel(midi - 8 * 3600);
  assert.equal(partis, 0);
  await rappel(midi); await rappel(midi + JOUR);
  assert.equal(partis, 1);
  m.maintenant = midi + 31 * JOUR;
  await m.entrer();
  assert.equal((await m.appeler({ geste: "copier", phrase: PHRASE })).statut, 200);
  await rappel(midi + 40 * JOUR);
  assert.equal(partis, 1);
  await rappel(midi + 62 * JOUR);
  assert.equal(partis, 2);
});
