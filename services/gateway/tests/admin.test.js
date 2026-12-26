// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Page d'administration des clés : connexion, limitation des essais, session, protection, enregistrement chiffré.
import assert from "node:assert/strict";
import { test } from "node:test";
import { connexion, enregistrer, lister, recherche, stockage, tester } from "../api/_lib/admin.js";
import { fournisseurs, viderCache } from "../api/_lib/config.js";
import { completer, etat } from "../api/_lib/passerelle.js";
import { memoire } from "./memoire.js";

const T0 = 1_796_000_000;
const MDP = "un-mot-de-passe-solide";

function env(extra = {}) {
  return {
    PASSERELLE_SECRET: "s".repeat(40),
    ADMIN_MOT_DE_PASSE: MDP,
    PASSERELLE_FOURNISSEURS: JSON.stringify([{ nom: "groq", url: "https://api.groq.exemple/v1", cle: "CLE_GROQ", modele: "m1" }]),
    CLE_GROQ: "gsk_ancienne_1234",
    ...extra,
  };
}

const req = (methode, corps, entetes = {}) =>
  new Request("https://passerelle.exemple/api/admin/x", {
    method: methode,
    ...(corps === undefined ? {} : { body: JSON.stringify(corps) }),
    headers: { "content-type": "application/json", "x-forwarded-for": "198.51.100.4", ...entetes },
  });

async function session(store, e = env()) {
  const r = await connexion(req("POST", { mot_de_passe: MDP }), { env: e, store, maintenant: T0 });
  assert.equal(r.status, 200);
  const c = r.headers.get("set-cookie");
  assert.match(c, /HttpOnly; Secure; SameSite=Strict/);
  return c.split(";")[0];
}

test("sans mot de passe d'administration (ou trop court) : tout est fermé (404)", async () => {
  viderCache();
  for (const e of [env({ ADMIN_MOT_DE_PASSE: "" }), env({ ADMIN_MOT_DE_PASSE: "court" })]) {
    const ctx = { env: e, store: memoire(), maintenant: T0 };
    assert.equal((await connexion(req("POST", { mot_de_passe: "court" }), ctx)).status, 404);
    assert.equal((await lister(req("GET"), ctx)).status, 404);
  }
});

test("connexion : mauvais mot de passe refusé, 5 essais par quart d'heure, session expirée refusée", async () => {
  viderCache();
  const store = memoire();
  const ctx = { env: env(), store, maintenant: T0 };
  for (let i = 0; i < 5; i++) assert.equal((await connexion(req("POST", { mot_de_passe: "faux" }), ctx)).status, 401);
  assert.equal((await connexion(req("POST", { mot_de_passe: MDP }), ctx)).status, 429);
  // Autre adresse : non bloquée. Quart d'heure suivant : de nouveau possible.
  assert.equal((await connexion(req("POST", { mot_de_passe: MDP }, { "x-forwarded-for": "192.0.2.9" }), ctx)).status, 200);
  assert.equal((await connexion(req("POST", { mot_de_passe: MDP }), { ...ctx, maintenant: T0 + 900 })).status, 200);

  const cookie = await session(memoire());
  assert.equal((await lister(req("GET", undefined, { cookie }), ctx)).status, 200);
  assert.equal((await lister(req("GET", undefined, { cookie }), { ...ctx, maintenant: T0 + 7201 })).status, 401);
  assert.equal((await lister(req("GET", undefined, { cookie: "ragoria_admin=9999999999.falsifie" }), ctx)).status, 401);
  // Changer le mot de passe invalide les sessions ouvertes.
  assert.equal((await lister(req("GET", undefined, { cookie }), { ...ctx, env: env({ ADMIN_MOT_DE_PASSE: "autre-mot-de-passe" }) })).status, 401);
});

test("liste : clés masquées ; enregistrement : en-tête exigé, clé conservée si vide, stockage chiffré, relais à jour", async () => {
  viderCache();
  const store = memoire();
  const ctx = { env: env(), store, maintenant: T0 };
  const cookie = await session(store);

  const l = await (await lister(req("GET", undefined, { cookie }), ctx)).json();
  assert.equal(l.origine, "reglages");
  assert.deepEqual(l.fournisseurs, [{ nom: "groq", url: "https://api.groq.exemple/v1", modele: "m1", modele_audio: "", modele_vision: "", modele_code: "", parametres: null, cle: "…1234" }]);
  assert.ok(!JSON.stringify(l).includes("gsk_ancienne"));

  const nouvelle = {
    fournisseurs: [
      { nom: "cerebras", url: "https://api.cerebras.exemple/v1", modele: "c1", cle: "csk_nouvelle_9876" },
      { nom: "groq-1", ancien_nom: "groq", url: "https://api.groq.exemple/v1/", modele: "m2", parametres: { reasoning_effort: "low" }, cle: "" },
    ],
  };
  assert.equal((await enregistrer(req("PUT", nouvelle, { cookie }), ctx)).status, 403); // sans x-ragoria-admin
  assert.equal((await enregistrer(req("PUT", nouvelle, { "x-ragoria-admin": "1" }), ctx)).status, 401); // sans session
  const ok = await enregistrer(req("PUT", nouvelle, { cookie, "x-ragoria-admin": "1" }), ctx);
  assert.equal(ok.status, 200);

  const brut = store.m.get("config/fournisseurs");
  assert.equal(typeof brut, "string");
  assert.ok(!brut.includes("csk_nouvelle") && !brut.includes("gsk_ancienne") && !brut.includes("cerebras"));

  const apres = await (await lister(req("GET", undefined, { cookie }), ctx)).json();
  assert.equal(apres.origine, "page");
  assert.deepEqual(apres.fournisseurs.map((f) => [f.nom, f.cle, f.url]), [
    ["cerebras", "…9876", "https://api.cerebras.exemple/v1"],
    ["groq-1", "…1234", "https://api.groq.exemple/v1"],
  ]);

  // Le relais utilise la nouvelle liste : cerebras d'abord, avec sa clé ; puis groq-1 avec l'ancienne clé et ses réglages.
  const appels = [];
  const fetchFn = async (url, init) => {
    appels.push({ url, auth: init.headers.authorization, corps: JSON.parse(init.body) });
    return new Response("{}", { status: url.includes("cerebras") ? 429 : 200, headers: { "content-type": "application/json" } });
  };
  const jeton = await (await import("../api/_lib/passerelle.js")).inscrireEssai(
    new Request("https://p.exemple/v1/essai", { method: "POST", body: JSON.stringify({ installation: "3f1c2b9e-1d2c-4a5b-8c6d-112233445566" }), headers: { "x-forwarded-for": "203.0.113.1" } }),
    { env: env(), store, maintenant: T0 },
  );
  const { jeton: j } = await jeton.json();
  const r = await completer(
    new Request("https://p.exemple/v1/chat/completions", { method: "POST", body: JSON.stringify({ messages: [{ role: "user", content: "?" }] }), headers: { authorization: `Bearer ${j}` } }),
    { env: env(), store, maintenant: T0, fetchFn },
  );
  assert.equal(r.status, 200);
  assert.deepEqual(appels.map((a) => [a.url, a.auth]), [
    ["https://api.cerebras.exemple/v1/chat/completions", "Bearer csk_nouvelle_9876"],
    ["https://api.groq.exemple/v1/chat/completions", "Bearer gsk_ancienne_1234"],
  ]);
  assert.equal(appels[1].corps.model, "m2");
  assert.equal(appels[1].corps.reasoning_effort, "low");

  // Un autre secret ne peut pas lire la configuration : retour aux réglages Vercel.
  viderCache();
  const autre = await fournisseurs(env({ PASSERELLE_SECRET: "t".repeat(40) }), store, { source: true });
  assert.equal(autre.origine, "reglages");
});

test("enregistrement : contrôles (nom, doublon, adresse https publique, clé manquante, JSON)", async () => {
  viderCache();
  const store = memoire();
  const ctx = { env: env(), store, maintenant: T0 };
  const cookie = await session(store);
  const h = { cookie, "x-ragoria-admin": "1" };
  const base = { nom: "x", url: "https://api.exemple.com/v1", modele: "m", cle: "k" };
  const cas = [
    [{ ...base, nom: "a b" }, /nom invalide/],
    [[base, { ...base }], /déjà utilisé/],
    [{ ...base, url: "http://api.exemple.com/v1" }, /adresse invalide/],
    [{ ...base, url: "https://127.0.0.1/v1" }, /adresse invalide/],
    [{ ...base, url: "https://localhost/v1" }, /adresse invalide/],
    [{ ...base, cle: "" }, /clé d'API manquante/],
    [{ ...base, modele: "" }, /modèle manquant/],
    [{ ...base, parametres: [1] }, /réglages invalides/],
  ];
  for (const [f, attendu] of cas) {
    const r = await enregistrer(req("PUT", { fournisseurs: Array.isArray(f) ? f : [f] }, h), ctx);
    assert.equal(r.status, 400);
    assert.match((await r.json()).message, attendu);
  }
  assert.equal(store.m.get("config/fournisseurs"), undefined);
  // Liste vide acceptée (tout retirer).
  assert.equal((await enregistrer(req("PUT", { fournisseurs: [] }, h), ctx)).status, 200);
  assert.deepEqual(await fournisseurs(env(), store), []);
});

test("tester une clé : liste des modèles du fournisseur, clé refusée, clé enregistrée réutilisée", async () => {
  viderCache();
  const store = memoire();
  const ctx = { env: env(), store, maintenant: T0 };
  const cookie = await session(store);
  const h = { cookie, "x-ragoria-admin": "1" };
  const vus = [];
  const fetchFn = async (url, init) => {
    vus.push([url, init.headers.authorization]);
    if (init.headers.authorization === "Bearer mauvaise") return new Response("{}", { status: 401 });
    return Response.json({ data: [{ id: "zeta" }, { id: "alpha" }] });
  };
  const ok = await (await tester(req("POST", { url: "https://api.exemple.com/v1", cle: "bonne" }, h), { ...ctx, fetchFn })).json();
  assert.deepEqual(ok, { ok: true, message: "Clé acceptée.", modeles: ["alpha", "zeta"] });
  const ko = await (await tester(req("POST", { url: "https://api.exemple.com/v1", cle: "mauvaise" }, h), { ...ctx, fetchFn })).json();
  assert.equal(ko.ok, false);
  assert.match(ko.message, /refusée/);
  await tester(req("POST", { url: "https://api.groq.exemple/v1", nom: "groq" }, h), { ...ctx, fetchFn });
  assert.deepEqual(vus.at(-1), ["https://api.groq.exemple/v1/models", "Bearer gsk_ancienne_1234"]);
  assert.equal((await tester(req("POST", { url: "https://api.exemple.com/v1", cle: "k" }, { cookie }), { ...ctx, fetchFn })).status, 403);
});

test("clé de recherche web : masquée, chiffrée, réglage Vercel en secours, test d'un crédit, protections", async () => {
  const store = memoire();
  const cookie = await session(store);
  const ctx = (fetchFn) => ({ env: env({ TAVILY_API_KEY: "tvly-vercel-9999" }), store, maintenant: T0 + 10, fetchFn });

  assert.equal((await recherche(req("GET"), ctx())).status, 401);
  let r = await recherche(req("GET", undefined, { cookie }), ctx());
  assert.deepEqual(await r.json(), { origine: "reglages", cle: "…9999" });

  r = await recherche(req("PUT", { cle: "tvly-page-4321" }, { cookie }), ctx());
  assert.equal(r.status, 403, "en-tête anti-requête d'un autre site exigé");
  r = await recherche(req("PUT", { cle: "tvly page" }, { cookie, "x-ragoria-admin": "1" }), ctx());
  assert.equal(r.status, 400);
  r = await recherche(req("PUT", { cle: "tvly-page-4321" }, { cookie, "x-ragoria-admin": "1" }), ctx());
  assert.equal(r.status, 200);
  assert.ok(![...store.m.values()].some((v) => String(v).includes("tvly-page")), "jamais en clair dans le stockage");
  r = await recherche(req("GET", undefined, { cookie }), ctx());
  assert.deepEqual(await r.json(), { origine: "page", cle: "…4321" });
  assert.equal((await (await etat(env(), store)).json()).recherche, true);

  const appels = [];
  const f = (statut) => async (url, init) => { appels.push({ url, init }); return new Response("{}", { status: statut }); };
  r = await recherche(req("POST", {}, { cookie, "x-ragoria-admin": "1" }), ctx(f(200)));
  assert.equal((await r.json()).ok, true);
  assert.equal(appels[0].url, "https://api.tavily.com/search");
  assert.equal(appels[0].init.headers.authorization, "Bearer tvly-page-4321");
  assert.equal(JSON.parse(appels[0].init.body).max_results, 1);
  r = await recherche(req("POST", { cle: "tvly-autre" }, { cookie, "x-ragoria-admin": "1" }), ctx(f(401)));
  assert.deepEqual(await r.json(), { ok: false, message: "Clé refusée par le moteur de recherche." });

  r = await recherche(req("PUT", { cle: "" }, { cookie, "x-ragoria-admin": "1" }), ctx());
  r = await recherche(req("GET", undefined, { cookie }), ctx());
  assert.deepEqual(await r.json(), { origine: "reglages", cle: "…9999" }, "clé de la page retirée : le réglage Vercel reprend");
  assert.equal((await (await etat(env(), memoire())).json()).recherche, false);
});

test("jauge du stockage : session exigée, chiffres sans contenu, panne dite clairement", async () => {
  const store = memoire();
  const ctx = { env: env(), store, maintenant: T0 };
  assert.equal((await stockage(req("GET"), ctx)).status, 401);
  const cookie = await session(store);
  const r = await stockage(req("GET", undefined, { cookie }), ctx);
  assert.deepEqual(await r.json(), { octets: 50e6, plafond: 400e6, lus: 1e6, plafond_lus: 4e9, pages: 2 });
  const panne = { ...store, etat: async () => { throw new Error("stockage refusé (503)"); } };
  assert.equal((await stockage(req("GET", undefined, { cookie }), { ...ctx, store: panne })).status, 503);
});

test("stockage en panne : la page ne dit pas « enregistré »", async () => {
  viderCache();
  const store = memoire();
  const cookie = await session(store);
  const ctx = { env: env(), store: { ...store, ecrire: async () => false }, maintenant: T0 };
  const entetes = { cookie, "x-ragoria-admin": "1" };
  const f = [{ nom: "groq", url: "https://api.groq.exemple/v1", modele: "m1" }];
  const r = await enregistrer(req("PUT", { fournisseurs: f }, entetes), ctx);
  assert.equal(r.status, 503);
  assert.match((await r.json()).message, /rien n'est enregistré/);
  assert.equal((await recherche(req("PUT", { cle: "tvly-essai" }, entetes), ctx)).status, 503);
});
