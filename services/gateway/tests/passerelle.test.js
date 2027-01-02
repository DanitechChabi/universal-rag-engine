// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Passerelle IA (ADR-0035) contre de faux fournisseurs : jetons, quotas, relais, licences, confidentialité.
import assert from "node:assert/strict";
import { generateKeyPairSync, sign } from "node:crypto";
import { existsSync, readFileSync } from "node:fs";
import { test } from "node:test";
import { CLE_BOUTIQUE, CLE_EDITEUR } from "../api/_lib/cles.js";
import { canonique } from "../api/_lib/jetons.js";
import { viderCache } from "../api/_lib/config.js";
import { completer, demander, etat, extraitTechnique, inscrireEssai, jetonsCode, jetonsReponse, lirePage, lireQuota, longueurQuiTient, modeles, rechercher, reglages, transcrire } from "../api/_lib/passerelle.js";
import { memoire } from "./memoire.js";

const T0 = 1_796_000_000;
const INSTALL = "3f1c2b9e-1d2c-4a5b-8c6d-112233445566";

function env(extra = {}) {
  return {
    PASSERELLE_SECRET: "s".repeat(40),
    PASSERELLE_FOURNISSEURS: JSON.stringify([
      { nom: "premier", url: "https://un.exemple/v1", cle: "CLE_UN", modele: "m1" },
      { nom: "second", url: "https://deux.exemple/v1", cle: "CLE_DEUX", modele: "m2" },
      { nom: "sans-cle", url: "https://trois.exemple/v1", cle: "CLE_ABSENTE", modele: "m3" },
    ]),
    CLE_UN: "k1", CLE_DEUX: "k2", ESSAI_QUESTIONS_PAR_JOUR: "3", ...extra,
  };
}

function faux(reponses) {
  const appels = [];
  const fn = async (url, init) => {
    appels.push({ url, init, corps: JSON.parse(init.body) });
    const r = reponses[url] ?? { statut: 500 };
    if (r.reseau) throw new Error("coupure");
    return new Response(r.corps ?? "data: {}\n\n", { status: r.statut, headers: { "content-type": "text/event-stream", ...(r.entetes || {}) } });
  };
  return { fn, appels };
}

const req = (url, corps, entetes = {}) =>
  new Request(`https://passerelle.exemple${url}`, { method: "POST", body: JSON.stringify(corps), headers: { "content-type": "application/json", ...entetes } });

async function jetonEssai(store, e = env(), t = T0, ip = "203.0.113.7") {
  const r = await inscrireEssai(req("/v1/essai", { installation: INSTALL }, { "x-forwarded-for": ip }), { env: e, store, maintenant: t });
  assert.equal(r.status, 200);
  return (await r.json()).jeton;
}

const question = { messages: [{ role: "user", content: "Quel est le loyer ?" }], stream: true, max_tokens: 99999 };

test("essai : jeton valable 7 jours, quota journalier, relais vers le second fournisseur si le premier sature", async () => {
  const store = memoire();
  const jeton = await jetonEssai(store);
  const f = faux({ "https://un.exemple/v1/chat/completions": { statut: 429 }, "https://deux.exemple/v1/chat/completions": { statut: 200, corps: "data: ok\n\n" } });
  const ctx = { env: env(), store, fetchFn: f.fn, maintenant: T0 + 60 };
  const r = await completer(req("/v1/chat/completions", question, { authorization: `Bearer ${jeton}` }), ctx);
  assert.equal(r.status, 200);
  assert.equal(await r.text(), "data: ok\n\n");
  assert.equal(r.headers.get("x-ragoria-fournisseur"), "second");
  assert.equal(f.appels[0].corps.model, "m1");
  assert.equal(f.appels[1].corps.model, "m2");
  assert.equal(f.appels[1].corps.max_tokens, 1024); // longueur plafonnée
  assert.equal(f.appels[1].init.headers.authorization, "Bearer k2"); // clé du fournisseur, jamais celle du client
  // Le premier, saturé (429), est écarté pour la journée : plus appelé ensuite.
  const r2 = await completer(req("/v1/chat/completions", question, { authorization: `Bearer ${jeton}` }), ctx);
  assert.equal(r2.status, 200);
  assert.equal(f.appels.length, 3);
  assert.equal(f.appels[2].url, "https://deux.exemple/v1/chat/completions");
  // Quota d'essai (3 par jour dans ce test) : la 4e question est refusée, sans appeler de fournisseur.
  await completer(req("/v1/chat/completions", question, { authorization: `Bearer ${jeton}` }), ctx);
  const refus = await completer(req("/v1/chat/completions", question, { authorization: `Bearer ${jeton}` }), ctx);
  assert.equal(refus.status, 429);
  assert.match((await refus.json()).error.message, /Quota du jour/);
  assert.equal(f.appels.length, 4);
  // Le lendemain, le quota repart.
  const demain = await completer(req("/v1/chat/completions", question, { authorization: `Bearer ${jeton}` }), { ...ctx, maintenant: T0 + 86400 });
  assert.equal(demain.status, 200);
  // Après 7 jours : essai terminé.
  const fin = await completer(req("/v1/chat/completions", question, { authorization: `Bearer ${jeton}` }), { ...ctx, maintenant: T0 + 8 * 86400 });
  assert.equal(fin.status, 401);
  assert.match((await fin.json()).error.message, /essai .* terminé/);
});

test("aucun contenu ni adresse IP en clair dans les compteurs", async () => {
  const store = memoire();
  const jeton = await jetonEssai(store);
  const f = faux({ "https://un.exemple/v1/chat/completions": { statut: 200 } });
  await completer(req("/v1/chat/completions", question, { authorization: `Bearer ${jeton}` }), { env: env(), store, fetchFn: f.fn, maintenant: T0 });
  const tout = JSON.stringify([...store.m.entries()]);
  assert.doesNotMatch(tout, /loyer|203\.0\.113\.7|3f1c2b9e/);
});

test("jetons refusés : absent, falsifié, autre secret", async () => {
  const store = memoire();
  const f = faux({});
  const ctx = { env: env(), store, fetchFn: f.fn, maintenant: T0 };
  for (const auth of [undefined, "Bearer n-importe-quoi", "Bearer essai.e30.AAAA"]) {
    const r = await completer(req("/v1/chat/completions", question, auth ? { authorization: auth } : {}), ctx);
    assert.equal(r.status, 401);
  }
  const autre = await jetonEssai(memoire(), env({ PASSERELLE_SECRET: "x".repeat(40) }));
  assert.equal((await completer(req("/v1/chat/completions", question, { authorization: `Bearer ${autre}` }), ctx)).status, 401);
  assert.equal(f.appels.length, 0);
});

test("inscriptions d'essai limitées par adresse et par jour", async () => {
  const store = memoire();
  const e = env({ INSCRIPTIONS_PAR_IP_PAR_JOUR: "2" });
  await jetonEssai(store, e);
  await jetonEssai(store, e);
  const r = await inscrireEssai(req("/v1/essai", { installation: INSTALL }, { "x-forwarded-for": "203.0.113.7" }), { env: e, store, maintenant: T0 });
  assert.equal(r.status, 429);
  assert.equal((await inscrireEssai(req("/v1/essai", { installation: "pas-un-uuid" }), { env: e, store, maintenant: T0 })).status, 400);
});

test("quotas par personne (ADR-0059) : administrateur plus large, plafond commun à l'installation", async () => {
  const store = memoire();
  const e = env({ ESSAI_QUESTIONS_ADMIN_PAR_JOUR: "5", ESSAI_QUESTIONS_INSTALLATION_PAR_JOUR: "10" });
  const jeton = await jetonEssai(store, e);
  const f = faux({ "https://un.exemple/v1/chat/completions": { statut: 200 } });
  const ctx = { env: e, store, fetchFn: f.fn, maintenant: T0 };
  const poser = (personne, role) => completer(req("/v1/chat/completions", question, {
    authorization: `Bearer ${jeton}`, ...(personne ? { "x-ragoria-personne": personne } : {}), ...(role ? { "x-ragoria-role": role } : {}),
  }), ctx);
  const alice = "a".repeat(32), bob = "b".repeat(32), chef = "c".repeat(32);

  // Membre : 3 questions ; un autre membre a les siennes.
  for (let i = 0; i < 3; i++) assert.equal((await poser(alice, "membre")).status, 200);
  const refus = await poser(alice, "membre");
  assert.equal(refus.status, 429);
  assert.match((await refus.json()).error.message, /\(3 questions\)/);
  assert.equal((await poser(bob, "membre")).status, 200);

  // Administrateur : 5 questions, et l'en-tête « restant » en tient compte.
  for (let i = 0; i < 4; i++) assert.equal((await poser(chef, "admin")).status, 200);
  const cinquieme = await poser(chef, "admin");
  assert.equal(cinquieme.status, 200);
  assert.equal(cinquieme.headers.get("x-ragoria-restant"), "0");
  const refusAdmin = await poser(chef, "admin");
  assert.equal(refusAdmin.status, 429);
  assert.match((await refusAdmin.json()).error.message, /5 questions pour un administrateur/);

  // Plafond de l'installation : 10 questions pour tout le monde (3 + 2 + 5), quelles que soient les personnes déclarées.
  assert.equal((await poser(bob, "membre")).status, 200);
  const plein = await poser("d".repeat(32), "admin");
  assert.equal(plein.status, 429);
  assert.match((await plein.json()).error.message, /installation atteint \(10 questions/);

  // Empreinte invalide : traitée comme un serveur ancien (compteur unique), jamais comme un administrateur.
  const store2 = memoire();
  const jeton2 = await jetonEssai(store2, e);
  const ctx2 = { env: e, store: store2, fetchFn: f.fn, maintenant: T0 };
  const brut = (personne) => completer(req("/v1/chat/completions", question, {
    authorization: `Bearer ${jeton2}`, "x-ragoria-personne": personne, "x-ragoria-role": "admin" }), ctx2);
  for (let i = 0; i < 3; i++) assert.equal((await brut(`pas une empreinte ${i}`)).status, 200);
  assert.equal((await brut("encore autre chose")).status, 429, "quota de membre, partagé");

  // Le lendemain, tout repart.
  assert.equal((await completer(req("/v1/chat/completions", question, { authorization: `Bearer ${jeton}`, "x-ragoria-personne": alice }),
    { ...ctx, maintenant: T0 + 86400 })).status, 200);
});

test("tous les fournisseurs indisponibles : message clair, quota non décompté", async () => {
  const store = memoire();
  const jeton = await jetonEssai(store);
  const f = faux({ "https://un.exemple/v1/chat/completions": { reseau: true }, "https://deux.exemple/v1/chat/completions": { statut: 503 } });
  const r = await completer(req("/v1/chat/completions", question, { authorization: `Bearer ${jeton}` }), { env: env(), store, fetchFn: f.fn, maintenant: T0 });
  assert.equal(r.status, 503);
  assert.match((await r.json()).error.message, /indisponible/);
  assert.equal([...store.m.keys()].filter((k) => k.startsWith("quota/")).length, 0);
});

test("licence signée par Archivexa acceptée ; signature falsifiée ou licence expirée refusées", async () => {
  const { publicKey, privateKey } = generateKeyPairSync("ed25519");
  const pem = publicKey.export({ type: "spki", format: "pem" });
  const signer = (payload) => {
    const doc = { payload, signature: sign(null, Buffer.from(canonique(payload)), privateKey).toString("base64") };
    return `licence.${Buffer.from(JSON.stringify(doc)).toString("base64url")}`;
  };
  const store = memoire();
  const f = faux({ "https://un.exemple/v1/chat/completions": { statut: 200 } });
  const ctx = { env: env({ ARCHIVEXA_CLE_PUBLIQUE: pem }), store, fetchFn: f.fn, maintenant: T0 };
  const ok = signer({ license_id: "L-1", organization: "Cabinet", license_type: "server", issued_at: "2026-12-01" });
  assert.equal((await completer(req("/v1/chat/completions", question, { authorization: `Bearer ${ok}` }), ctx)).status, 200);
  const doc = JSON.parse(Buffer.from(ok.slice(8), "base64url"));
  doc.payload.license_type = "entreprise"; // modifié après signature
  const falsifie = `licence.${Buffer.from(JSON.stringify(doc)).toString("base64url")}`;
  assert.equal((await completer(req("/v1/chat/completions", question, { authorization: `Bearer ${falsifie}` }), ctx)).status, 401);
  const expiree = signer({ license_id: "L-2", organization: "Cabinet", license_type: "server", issued_at: "2020-01-01", expires_at: "2021-01-01" });
  assert.equal((await completer(req("/v1/chat/completions", question, { authorization: `Bearer ${expiree}` }), ctx)).status, 401);
});

/** Une boutique d'essai : sa clé privée signe, la passerelle n'a que la clé publique. */
function boutique() {
  const { publicKey, privateKey } = generateKeyPairSync("ed25519");
  const jeton = (change = {}) => {
    const payload = { license_id: "RAG-C1", organization: "Étude Dossou", license_type: "server", issuer: "boutique", issued_at: "2026-12-01", starts_at: "2026-12-01", expires_at: "2027-06-30", max_users: 5, ...change };
    return `licence.${Buffer.from(JSON.stringify({ payload, signature: sign(null, Buffer.from(canonique(payload)), privateKey).toString("base64") })).toString("base64url")}`;
  };
  return { jeton, env: (e = {}) => env({ ARCHIVEXA_CLE_BOUTIQUE: publicKey.export({ type: "spki", format: "pem" }), ...e }) };
}

test("licence achetée en ligne : l'IA continue après l'essai, sans réglage de plus dans la passerelle", async () => {
  const b = boutique(), store = memoire(), f = faux({ "https://un.exemple/v1/chat/completions": { statut: 200 } });
  const poser = async (jeton, e = {}, t = T0) => (await completer(req("/v1/chat/completions", question, { authorization: `Bearer ${jeton}` }), { env: b.env(e), store, fetchFn: f.fn, maintenant: t }));
  assert.equal((await poser(b.jeton())).status, 200);
  // Les clés de la passerelle sont celles que l'application contient : ce que l'une accepte, l'autre l'accepte aussi.
  const livree = (nom) => { const u = new URL(`../../../core/src/urag_core/${nom}.pub`, import.meta.url); return existsSync(u) ? readFileSync(u, "utf8").trim() : ""; };
  assert.deepEqual([CLE_BOUTIQUE.trim(), CLE_EDITEUR.trim()], [livree("licence_boutique"), livree("licence_editeur")]);
  assert.equal(reglages({}).cleBoutique, CLE_BOUTIQUE);
  // La boutique ne signe que des licences bornées : une clé volée ne ferait pas une licence sans fin.
  for (const change of [{ expires_at: undefined }, { expires_at: "jamais" }, { max_users: undefined }, { max_users: 0 }, { issuer: undefined }, { license_type: "entreprise" }, { license_id: "" }])
    assert.equal((await poser(b.jeton(change))).status, 401, JSON.stringify(change));
  const finie = await poser(b.jeton(), {}, Date.parse("2027-07-01T00:00:00Z") / 1000);
  assert.deepEqual([finie.status, (await finie.json()).error.code], [401, "licence_expiree"]);
  const rendue = await poser(b.jeton(), { LICENCES_RETIREES: "RAG-X, RAG-C1" });
  assert.deepEqual([rendue.status, (await rendue.json()).error.code], [401, "licence_retiree"]);
  for (const faux of ["licence.", "licence.e30", `licence.${Buffer.from("[]").toString("base64url")}`, `licence.${Buffer.from('{"payload":[],"signature":""}').toString("base64url")}`]) assert.equal((await poser(faux)).status, 401);
});

test("qui a payé n'a jamais moins que pendant l'essai, et le plafond suit le nombre de personnes", async () => {
  const r = reglages({ ESSAI_QUESTIONS_PAR_JOUR: "150", LICENCE_RECHERCHES_PAR_JOUR: "1", ESSAI_PARTAGE_JOURS: "400" });
  assert.deepEqual([r.licenceParJour, r.licenceRecherchesParJour, r.licencePartageJours], [150, 10, 400]);
  const b = boutique(), store = memoire(), e = b.env({ LICENCE_QUESTIONS_PAR_JOUR: "4", LICENCE_QUESTIONS_INSTALLATION_PAR_JOUR: "6", ESSAI_QUESTIONS_INSTALLATION_PAR_JOUR: "6" });
  const quota = async (n, personne) => (await lireQuota(new Request("https://p/v1/quota", { headers: { authorization: `Bearer ${b.jeton({ max_users: n })}`, "x-ragoria-personne": personne } }), { env: e, store, maintenant: T0 })).json();
  assert.deepEqual([(await quota(1, "a".repeat(32))).quota, (await quota(1, "a".repeat(32))).restant], [4, 4]);
  // Six questions déjà posées par d'autres : la licence d'une personne est au plafond, celle de dix personnes non (3 chacune).
  const f = faux({ "https://un.exemple/v1/chat/completions": { statut: 200 } });
  for (const p of ["b", "b", "b", "c", "c", "c"]) await completer(req("/v1/chat/completions", question, { authorization: `Bearer ${b.jeton()}`, "x-ragoria-personne": p.repeat(32) }), { env: e, store, fetchFn: f.fn, maintenant: T0 });
  assert.equal((await quota(1, "a".repeat(32))).restant, 0);
  assert.equal((await quota(10, "a".repeat(32))).restant, 4);
});

test("état : sans aucun secret, fournisseurs sans clé ignorés", async () => {
  const r = await (await etat(env(), memoire())).json();
  assert.deepEqual(r.fournisseurs, ["premier", "second"]);
  assert.equal(r.pret, true);
  assert.deepEqual([r.licences, r.licence.questions_par_jour], [true, 100]);
  assert.doesNotMatch(JSON.stringify(r), /k1|k2|sss/);
});

test("limite par minute (Retry-After) : pause brève, pas toute la journée", async () => {
  const store = memoire();
  const jeton = await jetonEssai(store);
  const f = faux({
    "https://un.exemple/v1/chat/completions": { statut: 429, entetes: { "retry-after": "30" } },
    "https://deux.exemple/v1/chat/completions": { statut: 200 },
  });
  const ctx = (t) => ({ env: env(), store, fetchFn: f.fn, maintenant: t });
  const auth = { authorization: `Bearer ${jeton}` };
  assert.equal((await completer(req("/v1/chat/completions", question, auth), ctx(T0))).headers.get("x-ragoria-fournisseur"), "second");
  await completer(req("/v1/chat/completions", question, auth), ctx(T0 + 10)); // encore en pause : premier non appelé
  assert.equal(f.appels.filter((a) => a.url.startsWith("https://un")).length, 1);
  await completer(req("/v1/chat/completions", question, auth), ctx(T0 + 31)); // pause finie : premier réessayé
  assert.equal(f.appels.filter((a) => a.url.startsWith("https://un")).length, 2);
});

test("tous les fournisseurs à leur limite par minute : la durée d'attente est annoncée", async () => {
  const store = memoire();
  const jeton = await jetonEssai(store);
  const f = faux({
    "https://un.exemple/v1/chat/completions": { statut: 429, entetes: { "retry-after": "42" } },
    "https://deux.exemple/v1/chat/completions": { statut: 429, entetes: { "retry-after": "7" } },
  });
  const ctx = (t) => ({ env: env(), store, fetchFn: f.fn, maintenant: t });
  const demander = (t) => completer(req("/v1/chat/completions", question, { authorization: `Bearer ${jeton}` }), ctx(t));
  const refus = await demander(T0);
  assert.equal(refus.status, 503);
  assert.equal(refus.headers.get("retry-after"), "7");
  assert.match((await refus.json()).error.message, /revient dans 7 secondes/);
  assert.equal((await demander(T0 + 6)).headers.get("retry-after"), "1"); // pauses connues, aucun nouvel appel
  assert.equal(f.appels.length, 2);
  // Offre du jour épuisée partout : aucune durée promise.
  const vide = faux({
    "https://un.exemple/v1/chat/completions": { statut: 402 }, "https://deux.exemple/v1/chat/completions": { statut: 402 },
  });
  const fini = await completer(req("/v1/chat/completions", question, { authorization: `Bearer ${jeton}` }), { env: env(), store: memoire(), fetchFn: vide.fn, maintenant: T0 });
  assert.equal(fini.status, 503);
  assert.equal(fini.headers.get("retry-after"), null);
});

test("réglages propres au modèle transmis ; /v1/models contrôle le jeton", async () => {
  const store = memoire();
  const jeton = await jetonEssai(store);
  const e = env({ PASSERELLE_FOURNISSEURS: JSON.stringify([{ nom: "premier", url: "https://un.exemple/v1", cle: "CLE_UN", modele: "m1", parametres: { reasoning_effort: "low" } }]) });
  const f = faux({ "https://un.exemple/v1/chat/completions": { statut: 200 } });
  await completer(req("/v1/chat/completions", question, { authorization: `Bearer ${jeton}` }), { env: e, store, fetchFn: f.fn, maintenant: T0 });
  assert.equal(f.appels[0].corps.reasoning_effort, "low");
  assert.deepEqual(f.appels[0].corps.stream_options, { include_usage: true });
  const ok = modeles(new Request("https://p.exemple/v1/models", { headers: { authorization: `Bearer ${jeton}` } }), { env: e, maintenant: T0 });
  assert.equal(ok.status, 200);
  assert.equal((await ok.json()).data[0].id, "IA en ligne Archivexa");
  assert.equal(modeles(new Request("https://p.exemple/v1/models"), { env: e, maintenant: T0 }).status, 401);
});

// ------------------------------------------------------------------ dictée (ADR-0036)

function envAudio(extra = {}) {
  return env({
    PASSERELLE_FOURNISSEURS: JSON.stringify([
      { nom: "texte-seul", url: "https://un.exemple/v1", cle: "CLE_UN", modele: "m1" },
      { nom: "audio-a", url: "https://deux.exemple/v1", cle: "CLE_DEUX", modele: "m2", modele_audio: "whisper-a" },
      { nom: "audio-b", url: "https://trois.exemple/v1", cle: "CLE_TROIS", modele: "m3", modele_audio: "whisper-b" },
    ]),
    CLE_TROIS: "k3", ESSAI_AUDIO_PAR_JOUR: "2", ...extra,
  });
}

function reqAudio(jeton, { octets = 2000, type = "audio/webm", langue } = {}) {
  const f = new FormData();
  if (octets) f.append("file", new Blob([new Uint8Array(octets)], { type }), "voix.webm");
  if (langue) f.append("language", langue);
  return new Request("https://passerelle.exemple/v1/audio/transcriptions", { method: "POST", body: f, headers: jeton ? { authorization: `Bearer ${jeton}` } : {} });
}

test("dictée : relais vers les fournisseurs audio, bascule si saturé, quota séparé, rien de superflu renvoyé", async () => {
  const store = memoire();
  const e = envAudio();
  const jeton = await jetonEssai(store, e);
  const vus = [];
  const fetchFn = async (url, init) => {
    vus.push({ url, auth: init.headers.authorization, model: init.body.get("model"), langue: init.body.get("language"), fichier: init.body.get("file") });
    if (url.startsWith("https://deux")) return new Response("{}", { status: 429, headers: { "retry-after": "30" } });
    return Response.json({ text: "  Quel est le loyer ?  ", x_groq: { id: "interne" } });
  };
  const r = await transcrire(reqAudio(jeton), { env: e, store, fetchFn, maintenant: T0 });
  assert.equal(r.status, 200);
  assert.deepEqual(await r.json(), { text: "Quel est le loyer ?" });
  assert.equal(r.headers.get("x-ragoria-fournisseur"), "audio-b");
  assert.deepEqual(vus.map((v) => [v.url, v.auth, v.model, v.langue]), [
    ["https://deux.exemple/v1/audio/transcriptions", "Bearer k2", "whisper-a", "fr"],
    ["https://trois.exemple/v1/audio/transcriptions", "Bearer k3", "whisper-b", "fr"],
  ]);
  assert.equal(vus[1].fichier.size, 2000);
  assert.ok(!vus.some((v) => v.url.startsWith("https://un")), "fournisseur sans modèle audio jamais appelé");
  // Fournisseur saturé : écarté pendant le Retry-After seulement.
  assert.equal(store.m.get("pause/audio-a/audio"), T0 + 30);

  // Quota de dictées séparé de celui des questions : 2 par jour ici.
  assert.equal((await transcrire(reqAudio(jeton), { env: e, store, fetchFn, maintenant: T0 + 60 })).status, 200);
  const trop = await transcrire(reqAudio(jeton), { env: e, store, fetchFn, maintenant: T0 + 61 });
  assert.equal(trop.status, 429);
  assert.match((await trop.json()).error.message, /2 dictées/);
  const questions = [...store.m.keys()].filter((k) => k.startsWith("quota/"));
  assert.deepEqual(questions, [], "les dictées ne consomment pas le quota des questions");
});

test("dictée : jeton, taille, format, langue contrôlés ; aucun fournisseur audio → 503", async () => {
  const store = memoire();
  const e = envAudio();
  const jeton = await jetonEssai(store, e);
  const ok = async () => Response.json({ text: "x" });
  const ctx = { env: e, store, fetchFn: ok, maintenant: T0 };
  assert.equal((await transcrire(reqAudio(null), ctx)).status, 401);
  assert.equal((await transcrire(reqAudio("faux.jeton"), ctx)).status, 401);
  assert.equal((await transcrire(reqAudio(jeton, { octets: 0 }), ctx)).status, 400);
  assert.equal((await transcrire(reqAudio(jeton, { octets: 4 * 1024 * 1024 + 1 }), ctx)).status, 413);
  const f = new FormData();
  f.append("file", new Blob([new Uint8Array(10)], { type: "application/pdf" }), "doc.pdf");
  const pdf = new Request("https://p.exemple/v1/audio/transcriptions", { method: "POST", body: f, headers: { authorization: `Bearer ${jeton}` } });
  assert.equal((await transcrire(pdf, ctx)).status, 415);
  assert.equal((await transcrire(reqAudio(jeton, { langue: "fr; drop" }), ctx)).status, 400);
  const sansAudio = env(); // fournisseurs de texte seulement
  const r = await transcrire(reqAudio(await jetonEssai(memoire(), sansAudio)), { env: sansAudio, store: memoire(), fetchFn: ok, maintenant: T0 });
  assert.equal(r.status, 503);
  assert.match((await r.json()).error.message, /dictée en ligne/);
});

// ------------------------------------------------------------------ manuscrit (ADR-0046)

const PNG = Buffer.concat([Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]), Buffer.alloc(500)]).toString("base64");

function envVision(extra = {}) {
  return env({
    PASSERELLE_FOURNISSEURS: JSON.stringify([
      { nom: "texte-seul", url: "https://un.exemple/v1", cle: "CLE_UN", modele: "m1" },
      { nom: "vision-a", url: "https://deux.exemple/v1", cle: "CLE_DEUX", modele: "m2", modele_vision: "vision-a" },
      { nom: "vision-b", url: "https://trois.exemple/v1", cle: "CLE_TROIS", modele: "m3", modele_vision: "vision-b" },
    ]),
    CLE_TROIS: "k3", ESSAI_PAGES_MANUSCRITES_PAR_JOUR: "2", ...extra,
  });
}

function reqPage(jeton, corps = { image: PNG, type: "image/png" }) {
  return new Request("https://passerelle.exemple/v1/vision/transcription", {
    method: "POST", body: JSON.stringify(corps),
    headers: { "content-type": "application/json", ...(jeton ? { authorization: `Bearer ${jeton}` } : {}) },
  });
}

test("manuscrit : relais vers les modèles de vision, bascule si saturé, quota de pages séparé", async () => {
  const store = memoire();
  const e = envVision();
  const jeton = await jetonEssai(store, e);
  const vus = [];
  const fetchFn = async (url, init) => {
    vus.push({ url, corps: JSON.parse(init.body) });
    if (url.startsWith("https://deux")) return new Response("{}", { status: 429, headers: { "retry-after": "60" } });
    return Response.json({ choices: [{ message: { content: "  Reçu de M. Adjovi : 25 000 FCFA.  " } }], id: "interne" });
  };
  const r = await lirePage(reqPage(jeton), { env: e, store, fetchFn, maintenant: T0 });
  assert.equal(r.status, 200);
  assert.deepEqual(await r.json(), { text: "Reçu de M. Adjovi : 25 000 FCFA." });
  assert.equal(r.headers.get("x-ragoria-fournisseur"), "vision-b");
  assert.deepEqual(vus.map((v) => [v.url, v.corps.model]), [
    ["https://deux.exemple/v1/chat/completions", "vision-a"],
    ["https://trois.exemple/v1/chat/completions", "vision-b"],
  ]);
  const contenu = vus[1].corps.messages[0].content;
  assert.match(contenu[0].text, /n'invente rien/);
  assert.equal(contenu[1].image_url.url, `data:image/png;base64,${PNG}`);
  assert.equal(vus[1].corps.temperature, 0);
  assert.equal(store.m.get("pause/vision-a/vision"), T0 + 60);

  assert.equal((await lirePage(reqPage(jeton), { env: e, store, fetchFn, maintenant: T0 + 70 })).status, 200);
  const trop = await lirePage(reqPage(jeton), { env: e, store, fetchFn, maintenant: T0 + 71 });
  assert.equal(trop.status, 429);
  assert.match((await trop.json()).error.message, /2 pages manuscrites/);
  assert.deepEqual([...store.m.keys()].filter((k) => k.startsWith("quota/")), [], "quota des questions intact");
});

test("manuscrit : jeton, format et taille contrôlés ; sans modèle de vision → 503", async () => {
  const store = memoire();
  const e = envVision();
  const jeton = await jetonEssai(store, e);
  const ok = async () => Response.json({ choices: [{ message: { content: "x" } }] });
  const ctx = { env: e, store, fetchFn: ok, maintenant: T0 };
  assert.equal((await lirePage(reqPage(null), ctx)).status, 401);
  assert.equal((await lirePage(reqPage(jeton, { image: PNG, type: "image/gif" }), ctx)).status, 415);
  assert.equal((await lirePage(reqPage(jeton, { image: "PHN2Zz4=", type: "image/png" }), ctx)).status, 415);
  assert.equal((await lirePage(reqPage(jeton, { type: "image/png" }), ctx)).status, 400);
  const gros = "iVBORw0KGgo" + "A".repeat(4 * 1024 * 1024);
  assert.equal((await lirePage(reqPage(jeton, { image: gros, type: "image/png" }), ctx)).status, 413);
  assert.equal((await lirePage(reqPage(jeton, { image: PNG, type: "image/png", langue: "fra" }), ctx)).status, 400);

  const sans = env({ PASSERELLE_FOURNISSEURS: JSON.stringify([{ nom: "t", url: "https://un.exemple/v1", cle: "CLE_UN", modele: "m1" }]) });
  const j2 = await jetonEssai(memoire(), sans);
  assert.equal((await lirePage(reqPage(j2), { env: sans, store: memoire(), fetchFn: ok, maintenant: T0 })).status, 503);
});

test("recherche web : jeton exigé, clé côté passerelle, résultats nettoyés, quota, pause si crédits épuisés", async () => {
  const store = memoire();
  const jeton = await jetonEssai(store);
  const auth = { authorization: `Bearer ${jeton}` };
  const tavily = (statut, corps) => {
    const appels = [];
    return { appels, fn: async (url, init) => { appels.push({ url, init, corps: JSON.parse(init.body) }); return new Response(JSON.stringify(corps ?? {}), { status: statut }); } };
  };
  const e = env({ TAVILY_API_KEY: "tvly-cle", ESSAI_RECHERCHES_PAR_JOUR: "2" });
  const ctx = (f, extra = {}) => ({ env: e, store, fetchFn: f.fn, maintenant: T0 + 60, ...extra });

  let f = tavily(200, {});
  assert.equal((await rechercher(req("/v1/recherche", { question: "x y" }), ctx(f))).status, 401);
  assert.equal((await rechercher(req("/v1/recherche", { question: "" }, auth), ctx(f))).status, 400);
  assert.equal((await rechercher(req("/v1/recherche", { question: "a".repeat(401) }, auth), ctx(f))).status, 413);
  let r = await rechercher(req("/v1/recherche", { question: "taux TVA" }, auth), { ...ctx(f), env: env() });
  assert.equal(r.status, 503);
  assert.equal((await r.json()).error.code, "non_configuree");
  assert.equal(f.appels.length, 0);

  f = tavily(200, { results: [
    { title: "Taux de TVA", url: "https://www.impots.exemple/tva", content: "Le taux normal\u0000 est   de 20 %.", score: 0.9, published_date: "2026-01-03T10:00:00Z" },
    { title: "Piège", url: "javascript:alert(1)", content: "x" },
    { title: "Sans extrait", url: "https://b.exemple", content: "" },
  ] });
  r = await rechercher(req("/v1/recherche", { question: "taux TVA", langue: "fr" }, auth), ctx(f));
  assert.equal(r.status, 200);
  assert.deepEqual(await r.json(), { resultats: [{ titre: "Taux de TVA", url: "https://www.impots.exemple/tva", extrait: "Le taux normal est de 20 %.", date: "2026-01-03" }] });
  assert.equal(f.appels[0].url, "https://api.tavily.com/search");
  assert.equal(f.appels[0].init.headers.authorization, "Bearer tvly-cle");
  assert.deepEqual([f.appels[0].corps.query, f.appels[0].corps.search_depth, f.appels[0].corps.max_results], ["taux TVA", "basic", 5]);
  assert.ok(![...store.m.values()].some((v) => String(v).includes("TVA")), "ni question ni résultat conservés");

  r = await rechercher(req("/v1/recherche", { question: "deux" }, auth), ctx(f));
  assert.equal(r.status, 200);
  r = await rechercher(req("/v1/recherche", { question: "trois" }, auth), ctx(f));
  assert.equal(r.status, 429, "quota de 2 recherches par jour pour l'essai");

  const store2 = memoire();
  const j2 = await jetonEssai(store2);
  f = tavily(432, { detail: { error: "plan limit" } });
  r = await rechercher(req("/v1/recherche", { question: "a b" }, { authorization: `Bearer ${j2}` }), { ...ctx(f), store: store2 });
  assert.equal(r.status, 503);
  f = tavily(200, { results: [] });
  r = await rechercher(req("/v1/recherche", { question: "a b" }, { authorization: `Bearer ${j2}` }), { ...ctx(f), store: store2 });
  assert.equal(r.status, 503, "crédits épuisés : moteur mis de côté jusqu'au lendemain");
  assert.equal(f.appels.length, 0);
  r = await rechercher(req("/v1/recherche", { question: "a b" }, { authorization: `Bearer ${j2}` }), { ...ctx(f), store: store2, maintenant: T0 + 86400 });
  assert.equal(r.status, 200);
});

test("démonstration publique : l'essai d'une installation listée ne se termine pas, les autres si", async () => {
  const store = memoire();
  const jeton = await jetonEssai(store);
  const f = faux({ "https://un.exemple/v1/chat/completions": { statut: 200, corps: "data: ok\n\n" } });
  const apres = T0 + 30 * 86400;
  // Non listée : essai terminé, et l'identifiant d'installation est écrit au journal pour l'exploitant.
  const journal = [];
  const warn = console.warn;
  console.warn = (m) => journal.push(m);
  try {
    const fin = await completer(req("/v1/chat/completions", question, { authorization: `Bearer ${jeton}` }), { env: env(), store, fetchFn: f.fn, maintenant: apres });
    assert.equal(fin.status, 401);
  } finally {
    console.warn = warn;
  }
  assert.deepEqual(journal, [`essai terminé : installation ${INSTALL}`]);
  // Listée (casse et espaces indifférents) : la démonstration répond toujours, quotas d'essai inchangés.
  const demo = env({ ESSAI_INSTALLATIONS_SANS_FIN: ` autre-id , ${INSTALL.toUpperCase()} ` });
  const ok = await completer(req("/v1/chat/completions", question, { authorization: `Bearer ${jeton}` }), { env: demo, store, fetchFn: f.fn, maintenant: apres });
  assert.equal(ok.status, 200);
  for (let i = 0; i < 2; i++) await completer(req("/v1/chat/completions", question, { authorization: `Bearer ${jeton}` }), { env: demo, store, fetchFn: f.fn, maintenant: apres });
  const quota = await completer(req("/v1/chat/completions", question, { authorization: `Bearer ${jeton}` }), { env: demo, store, fetchFn: f.fn, maintenant: apres });
  assert.equal(quota.status, 429);
});

test("réponses plus longues : plancher dans la place laissée par la limite par minute du fournisseur", () => {
  const sans = reglages({});
  assert.equal(jetonsReponse(1000, 12000, sans), 1000); // réglage par défaut : rien ne change
  assert.equal(jetonsReponse(99999, 12000, sans), 1024);
  const r = reglages({ MAX_JETONS_REPONSE: "4096", JETONS_REPONSE_PLANCHER: "4096", JETONS_PAR_MINUTE_FOURNISSEUR: "8000" });
  assert.equal(jetonsReponse(1000, 3000, r), 4096); // courte question : réponse longue
  assert.equal(jetonsReponse(1000, 15000, r), 8000 - 5000 - 300); // longs extraits : ce qui reste de place
  assert.equal(jetonsReponse(1000, 30000, r), 1000); // plus de place : jamais moins qu'avant
  assert.equal(jetonsReponse(6000, 3000, r), 4096); // borne haute
});

test("indicateur de quota : questions restantes lues sans rien compter, et données à chaque réponse ou refus", async () => {
  const store = memoire();
  const e = env({ ESSAI_QUESTIONS_PAR_JOUR: "3" });
  const jeton = await jetonEssai(store, e);
  const f = faux({ "https://un.exemple/v1/chat/completions": { statut: 200 } });
  const ctx = { env: e, store, fetchFn: f.fn, maintenant: T0 };
  const alice = { authorization: `Bearer ${jeton}`, "x-ragoria-personne": "a".repeat(32), "x-ragoria-role": "membre" };
  const lire = async () => (await lireQuota(new Request("https://passerelle.test/v1/quota", { headers: alice }), ctx)).json();
  const recharge = new Date((Math.floor(T0 / 86400) + 1) * 86400 * 1000).toISOString();

  assert.deepEqual(await lire(), { restant: 3, quota: 3, recharge });
  assert.deepEqual(await lire(), { restant: 3, quota: 3, recharge }); // la lecture ne consomme rien
  const premiere = await completer(req("/v1/chat/completions", question, alice), ctx);
  assert.equal(premiere.headers.get("x-ragoria-restant"), "2");
  assert.equal(premiere.headers.get("x-ragoria-quota"), "3");
  assert.equal(premiere.headers.get("x-ragoria-recharge"), recharge);
  assert.equal((await lire()).restant, 2);
  for (let i = 0; i < 2; i++) await completer(req("/v1/chat/completions", question, alice), ctx);
  const refus = await completer(req("/v1/chat/completions", question, alice), ctx);
  assert.equal(refus.status, 429);
  assert.equal(refus.headers.get("x-ragoria-restant"), "0");
  assert.equal((await lire()).restant, 0);

  // Jeton refusé : pas de chiffre inventé.
  const mauvais = await lireQuota(new Request("https://passerelle.test/v1/quota", { headers: { authorization: "Bearer faux" } }), ctx);
  assert.equal(mauvais.status, 401);
});

const CODE = { "x-ragoria-usage": "code" };

test("code : modèle de code d'abord, réponse plus longue, étapes d'une même demande comptées une seule fois", async () => {
  const store = memoire();
  const e = env({
    ESSAI_QUESTIONS_PAR_JOUR: "1",
    ESSAI_QUESTIONS_INSTALLATION_PAR_JOUR: "2",
    PASSERELLE_FOURNISSEURS: JSON.stringify([
      { nom: "premier", url: "https://un.exemple/v1", cle: "CLE_UN", modele: "m1" },
      { nom: "second", url: "https://deux.exemple/v1", cle: "CLE_DEUX", modele: "m2", modele_code: "m2-code" },
    ]),
  });
  viderCache();
  const jeton = await jetonEssai(store, e);
  const f = faux({ "https://un.exemple/v1/chat/completions": { statut: 200 }, "https://deux.exemple/v1/chat/completions": { statut: 200 } });
  const ctx = { env: e, store, fetchFn: f.fn, maintenant: T0 + 60 };
  const demander = (entetes) => completer(req("/v1/chat/completions", question, { authorization: `Bearer ${jeton}`, ...entetes }), ctx);
  // Préparation (requêtes à chercher) : une étape, pas une question.
  let r = await demander({ ...CODE, "x-ragoria-suite": "1" });
  assert.equal(r.status, 200);
  assert.equal(r.headers.get("x-ragoria-restant"), "1");
  r = await demander(CODE);
  assert.equal(r.headers.get("x-ragoria-restant"), "0");
  assert.equal(f.appels[1].corps.model, "m2-code");
  assert.equal(f.appels[1].corps.max_tokens, 6000);
  // Reprise d'un code coupé : elle passe bien que la seule question du jour soit posée.
  assert.equal((await demander({ ...CODE, "x-ragoria-suite": "1" })).status, 200);
  // Une nouvelle demande, elle, attend demain.
  assert.equal((await demander(CODE)).status, 429);
  assert.equal((await demander({})).status, 429);
  // Une question ordinaire a elle aussi des étapes (reformulation, deuxième lecture) : même règle, même plafond.
  assert.equal((await demander({ "x-ragoria-suite": "1" })).status, 200);
  // Les étapes sont bornées elles aussi (2 questions pour l'installation, 3 étapes par question).
  for (let i = 0; i < 3; i += 1) assert.equal((await demander({ ...CODE, "x-ragoria-suite": "1" })).status, 200);
  assert.equal((await demander({ ...CODE, "x-ragoria-suite": "1" })).status, 429);
  viderCache();
});

test("code : une question ordinaire garde son modèle et sa longueur", async () => {
  viderCache();
  const store = memoire();
  const jeton = await jetonEssai(store);
  const f = faux({ "https://un.exemple/v1/chat/completions": { statut: 200 } });
  await completer(req("/v1/chat/completions", question, { authorization: `Bearer ${jeton}` }), { env: env(), store, fetchFn: f.fn, maintenant: T0 + 60 });
  assert.equal(f.appels[0].corps.max_tokens, 1024);
  assert.equal(f.appels[0].corps.model, "m1");
});

test("code : demande trop longue pour la limite par minute, reprise plus courte chez le même fournisseur", async () => {
  viderCache();
  const store = memoire();
  const jeton = await jetonEssai(store);
  const appels = [];
  const fetchFn = async (url, init) => {
    const corps = JSON.parse(init.body);
    appels.push({ url, corps });
    if (corps.max_tokens > 3000) {
      return new Response(JSON.stringify({ error: { message: "Request too large for model on tokens per minute (TPM): Limit 8000, Requested 11240" } }), { status: 413 });
    }
    return new Response("data: ok\n\n", { status: 200 });
  };
  const r = await completer(req("/v1/chat/completions", question, { authorization: `Bearer ${jeton}`, ...CODE }), { env: env(), store, fetchFn, maintenant: T0 + 60 });
  assert.equal(r.status, 200);
  assert.deepEqual(appels.map((a) => a.corps.max_tokens), [6000, 2700]);
  assert.equal(r.headers.get("x-ragoria-fournisseur"), "premier");
  assert.equal(longueurQuiTient("Limit 8000, Requested 14500", 6000), 0); // la demande seule ne tient pas
  assert.equal(longueurQuiTient("autre message", 6000), 0);
  const reglagesCode = reglages(env({ JETONS_PAR_MINUTE_FOURNISSEUR: "8000" }));
  assert.equal(jetonsCode(9000, 12000, reglagesCode), 3700); // 8000 − 4000 − 300
  assert.equal(jetonsCode(9000, 60000, reglagesCode), 1024); // jamais moins qu'une réponse ordinaire
});

test("recherche d'exemples : sites techniques préférés, extraits réduits aux blocs de code", async () => {
  viderCache();
  const store = memoire();
  const e = env({ TAVILY_API_KEY: "tvly-essai" });
  const jeton = await jetonEssai(store, e);
  const appels = [];
  const page = "# Titre\n\nVoici comment trier.\n\n```python\nliste = sorted(valeurs, key=lambda v: v.date)\nprint(liste)\n```\n\nFin.";
  const fetchFn = async (url, init) => {
    const corps = JSON.parse(init.body);
    appels.push(corps);
    if (appels.length === 1) return new Response("{}", { status: 400 }); // réglage refusé : recherche ordinaire
    return new Response(JSON.stringify({ results: [{ title: "Tri", url: "https://docs.python.org/3/howto/sorting.html", content: "Résumé", raw_content: page }] }), { status: 200 });
  };
  const r = await rechercher(req("/v1/recherche", { question: "python sort by date key", langue: "en", usage: "code" }, { authorization: `Bearer ${jeton}` }), { env: e, store, fetchFn, maintenant: T0 + 60 });
  assert.equal(r.status, 200);
  const { resultats } = await r.json();
  assert.equal(resultats[0].extrait, "Voici comment trier.\nliste = sorted(valeurs, key=lambda v: v.date)\nprint(liste)");
  assert.ok(appels[0].include_domains.includes("docs.python.org"));
  assert.ok(appels[0].include_domains.length <= 300);
  assert.equal(appels[1].include_domains, undefined);
  assert.equal(extraitTechnique("sans code", "le résumé"), "le résumé");
  assert.ok(extraitTechnique("```\n" + "x = 1\n".repeat(2000) + "```", "").length <= 1800);
});

test("deux questions au même instant comptent pour deux, et chaque compteur s'efface de lui-même", async () => {
  const store = memoire();
  const jeton = await jetonEssai(store);
  const f = faux({ "https://un.exemple/v1/chat/completions": { statut: 200 } });
  const poser = () => completer(req("/v1/chat/completions", question, { authorization: `Bearer ${jeton}` }), { env: env(), store, fetchFn: f.fn, maintenant: T0 });
  await Promise.all([poser(), poser()]);
  const quotas = [...store.m].filter(([k]) => k.startsWith("quota"));
  assert.deepEqual(quotas.map(([, n]) => n), [2, 2]);
  for (const [k] of store.m) assert.ok(store.fins.get(k).fin > T0 && store.fins.get(k).fin <= T0 + 2 * 86400, k);
});

test("un fournisseur muet est abandonné, la réponse commencée ne l'est pas", async () => {
  const muet = (_, { signal }) => new Promise((_ok, non) => signal.addEventListener("abort", () => non(signal.reason)));
  await assert.rejects(demander(muet, "https://un.exemple", {}, 20));
  let vu;
  const rapide = async (_, { signal }) => { vu = signal; return new Response("ok"); };
  assert.equal(await (await demander(rapide, "https://un.exemple", {}, 20)).text(), "ok");
  await new Promise((suite) => setTimeout(suite, 40));
  assert.equal(vu.aborted, false); // le minuteur s'arrête dès que la réponse commence
});
