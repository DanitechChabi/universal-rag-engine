// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Porte d'entrée du stockage (ADR-0102) : qui entre, où, et ce qui est refusé.
// Lancer : node --test services/stockage/tests/*.test.mjs
import assert from "node:assert/strict";
import crypto from "node:crypto";
import { beforeEach, test } from "node:test";
import { creerService } from "../supabase/functions/stockage/service.js";

const { publicKey, privateKey } = crypto.generateKeyPairSync("rsa", { modulusLength: 2048 });
const autre = crypto.generateKeyPairSync("rsa", { modulusLength: 2048 });
const T0 = 1_800_000_000;
let t, publiees, lectures, appels, service, panne;

beforeEach(() => {
  t = T0;
  lectures = 0;
  appels = [];
  panne = null;
  publiees = [{ ...publicKey.export({ format: "jwk" }), kid: "k1", use: "sig", alg: "RS256" }];
  service = creerService({
    equipe: { id: "team_a", slug: "archivexa" },
    projets: { prj_site: "site", prj_ia: "passerelle" },
    maintenant: () => t,
    fetchFn: async (url) => {
      assert.equal(url, "https://oidc.vercel.com/.well-known/jwks");
      lectures += 1;
      return new Response(JSON.stringify({ keys: publiees }));
    },
    executer: async (espace, operations) => {
      if (panne) throw panne;
      appels.push([espace, operations]);
      return operations.map(() => ({ valeur: 1 }));
    },
  });
});

const bon = () => ({
  iss: "https://oidc.vercel.com/archivexa", aud: "https://vercel.com/archivexa", exp: t + 7200, nbf: t - 5, iat: t - 5,
  sub: "owner:archivexa:project:ragoria-ia:environment:production", owner: "archivexa", owner_id: "team_a",
  project: "ragoria-ia", project_id: "prj_ia", environment: "production",
});
function jeton(contenu = {}, cle = privateKey, tete = {}) {
  const p = [{ alg: "RS256", typ: "JWT", kid: "k1", ...tete }, { ...bon(), ...contenu }].map((x) => Buffer.from(JSON.stringify(x)).toString("base64url")).join(".");
  return `${p}.${crypto.sign("RSA-SHA256", Buffer.from(p), cle).toString("base64url")}`;
}
const demander = (j, corps = { operations: [{ op: "lire", cle: "a" }] }, method = "POST") =>
  service(new Request("https://x.supabase.co/functions/v1/stockage", {
    method, headers: j === null ? {} : { authorization: `Bearer ${j}` }, body: method === "GET" ? undefined : typeof corps === "string" ? corps : JSON.stringify(corps),
  }));

test("chaque projet n'entre que dans son espace, même s'il en demande un autre", async () => {
  const r = await demander(jeton(), { espace: "site", operations: [{ op: "lire", cle: "a", espace: "site" }] });
  assert.equal(r.status, 200);
  assert.deepEqual(await r.json(), { resultats: [{ valeur: 1 }] });
  assert.equal(r.headers.get("cache-control"), "no-store");
  assert.equal((await demander(jeton({ project_id: "prj_site", iss: "https://oidc.vercel.com" }))).status, 200);
  assert.deepEqual(appels.map(([e]) => e), ["passerelle", "site"]);
  assert.equal(lectures, 1, "les clés de Vercel sont gardées en mémoire");
});

test("tout autre jeton est refusé sans toucher à la base", async () => {
  const refus = [
    jeton({ project_id: "prj_inconnu" }), jeton({ project_id: "constructor" }), jeton({ owner_id: "team_b" }), jeton({ environment: "preview" }), jeton({ environment: "development" }),
    jeton({ exp: t - 1 }), jeton({ exp: undefined }), jeton({ nbf: t + 600 }), jeton({ aud: "https://vercel.com/autre" }), jeton({ iss: "https://oidc.vercel.com/autre" }),
    jeton({ iss: "https://exemple.org" }), jeton({}, autre.privateKey), jeton({}, privateKey, { alg: "none" }), jeton({}, privateKey, { alg: "HS256" }),
    jeton({}, privateKey, { kid: "k2" }), jeton().slice(0, -8), "a.b.c", "", null,
  ];
  for (const j of refus) assert.equal((await demander(j)).status, 401);
  const [tete, , sceau] = jeton().split(".");
  const maquille = Buffer.from(JSON.stringify({ ...bon(), project_id: "prj_site" })).toString("base64url");
  assert.equal((await demander(`${tete}.${maquille}.${sceau}`)).status, 401, "contenu changé après signature");
  assert.equal(appels.length, 0);
});

test("un faux jeton ne fait pas relire les clés à chaque fois ; un changement de clé est suivi", async () => {
  for (let i = 0; i < 5; i++) await demander(jeton({}, privateKey, { kid: `faux-${i}` }));
  assert.equal(lectures, 1);
  publiees = [{ ...autre.publicKey.export({ format: "jwk" }), kid: "k9", use: "sig", alg: "RS256" }];
  t += 61;
  assert.equal((await demander(jeton({}, autre.privateKey, { kid: "k9" }))).status, 200);
  assert.equal(lectures, 2);
});

test("demandes mal formées, trop lourdes, base en panne", async () => {
  assert.equal((await demander(jeton(), undefined, "GET")).status, 405);
  for (const c of ["pas du json", {}, { operations: [] }, { operations: "lire" }, "null"]) assert.equal((await demander(jeton(), c)).status, 400);
  assert.equal((await demander(jeton(), { operations: [{ op: "ecrire", cle: "a", valeur: "x".repeat(4_000_000) }] })).status, 413);
  const journal = console.error;
  console.error = () => {};
  try {
    panne = Object.assign(new Error("operation inconnue"), { code: "22023" });
    assert.equal((await demander(jeton())).status, 400);
    panne = new Error("connexion perdue vers db.interne");
    const r = await demander(jeton());
    assert.equal(r.status, 503);
    assert.ok(!(await r.text()).includes("db.interne"), "le détail reste dans le journal");
  } finally {
    console.error = journal;
  }
});
