// Publication de l'installateur (ADR-0098) : identité de la fabrication GitHub, envoi, annonce, téléchargement.
import assert from "node:assert/strict";
import crypto from "node:crypto";
import { beforeEach, test } from "node:test";

const blob = new Map();
const JETON = "vercel_blob_rw_essai_faux";
const { publicKey, privateKey } = crypto.generateKeyPairSync("rsa", { modulusLength: 2048 });
const intrus = crypto.generateKeyPairSync("rsa", { modulusLength: 2048 }).privateKey;
const rep = (corps, statut = 200) => new Response(JSON.stringify(corps), { status: statut, headers: { "content-type": "application/json" } });

let suspendu = false; // ce que Vercel répond quand l'offre gratuite est dépassée
globalThis.fetch = async (url, init = {}) => {
  url = String(url);
  if (suspendu && url.includes("blob")) return rep({ error: { code: "forbidden" } }, 403);
  if (url === "https://token.actions.githubusercontent.com/.well-known/jwks") return rep({ keys: [{ ...publicKey.export({ format: "jwk" }), kid: "k1" }] });
  assert.equal(init.headers.authorization, `Bearer ${JETON}`);
  if (url === "https://vercel.com/api/blob/signed-token") {
    const b = JSON.parse(init.body);
    assert.deepEqual(b.operations, ["get"]);
    return rep({ clientSigningToken: "cle-du-jour", delegationToken: `delegation-${b.validUntil}` });
  }
  if (url === "https://vercel.com/api/blob/delete") {
    for (const u of JSON.parse(init.body).urls) blob.delete(u.slice(6));
    return rep({});
  }
  if (url.startsWith("https://vercel.com/api/blob")) {
    const u = new URL(url);
    if (init.method === "PUT") {
      const k = u.searchParams.get("pathname");
      if (blob.has(k) && !init.headers["x-allow-overwrite"]) return rep({ error: "exists" }, 400);
      blob.set(k, String(init.body));
      return rep({ pathname: k });
    }
    return rep({ blobs: [...blob].filter(([k]) => k.startsWith(u.searchParams.get("prefix"))).map(([k, v]) => ({ pathname: k, url: `mem://${k}`, size: v.taille ?? v.length })) });
  }
  if (url.startsWith("https://essai.private.blob.vercel-storage.com/")) {
    const k = decodeURIComponent(new URL(url).pathname.slice(1));
    return blob.has(k) ? rep(JSON.parse(blob.get(k))) : rep({}, 404);
  }
  throw new Error(`appel inattendu : ${url}`);
};
process.env.BLOB_READ_WRITE_TOKEN = JETON;
const { GET, POST, PUT } = await import("../api/telechargement.js");
const { comparer } = await import("../api/_publication.js");

const SHA = "a".repeat(64);
const TAILLE = 253_000_000;
const bon = () => ({
  iss: "https://token.actions.githubusercontent.com", aud: "https://ragoria.vercel.app", exp: Date.now() / 1000 + 300, nbf: Date.now() / 1000 - 10,
  repository: "DanitechChabi/universal-rag-engine", ref: "refs/heads/claude/phase-9-assistant", event_name: "push",
  workflow_ref: "DanitechChabi/universal-rag-engine/.github/workflows/desktop.yml@refs/heads/claude/phase-9-assistant",
});
function jeton(contenu = {}, cle = privateKey, tete = {}) {
  const p = [{ alg: "RS256", typ: "JWT", kid: "k1", ...tete }, { ...bon(), ...contenu }].map((x) => Buffer.from(JSON.stringify(x)).toString("base64url")).join(".");
  return `${p}.${crypto.sign("RSA-SHA256", Buffer.from(p), cle).toString("base64url")}`;
}
const publier = (corps, j = jeton()) => PUT(new Request("https://ragoria.vercel.app/api/telechargement", { method: "PUT", headers: { authorization: `Bearer ${j}` }, body: JSON.stringify(corps) }));
const demander = () => POST(new Request("https://ragoria.vercel.app/api/telechargement", {
  method: "POST", headers: { "content-type": "application/json", origin: "https://ragoria.vercel.app" },
  body: JSON.stringify({ retour_id: "11111111-2222-4333-8444-555555555555", plateforme: "windows" }),
}));
async function publierVersion(version) {
  assert.equal((await publier({ etape: "ouvrir", version, taille: TAILLE })).status, 200);
  blob.set(`windows/Ragoria_${version}_x64-setup.exe`, { taille: TAILLE });
  const r = await publier({ etape: "annoncer", version, taille: TAILLE, sha256: SHA });
  assert.equal(r.status, 200);
  return r.json();
}

beforeEach(() => {
  blob.clear();
  blob.set("prospects/11111111-2222-4333-8444-555555555555.json", "{}");
});

test("seule la fabrication de Ragoria peut publier", async () => {
  const demande = { etape: "ouvrir", version: "0.2.0", taille: TAILLE };
  const refus = [
    jeton({ repository: "autre/depot" }), jeton({ aud: "https://autre.site" }), jeton({ ref: "refs/heads/essai" }), jeton({ exp: 1 }),
    jeton({ workflow_ref: "DanitechChabi/universal-rag-engine/.github/workflows/autre.yml@refs/heads/main" }), jeton({ event_name: "pull_request" }),
    jeton({}, intrus), jeton({}, privateKey, { alg: "none" }), jeton({}, privateKey, { kid: "inconnu" }), "nimporte.quoi", "",
  ];
  for (const j of refus) assert.equal((await publier(demande, j)).status, 403);
  assert.equal((await publier(demande)).status, 200);
});

test("le jeton d'envoi ne vaut que pour ce fichier et cette taille", async () => {
  const { chemin, jeton: j } = await (await publier({ etape: "ouvrir", version: "0.2.0", taille: TAILLE })).json();
  assert.equal(chemin, "windows/Ragoria_0.2.0_x64-setup.exe");
  assert.match(j, /^vercel_blob_client_essai_/);
  const [sceau, demande] = Buffer.from(j.split("_")[4], "base64").toString().split(".");
  assert.equal(sceau, crypto.createHmac("sha256", JETON).update(demande).digest("hex"));
  const d = JSON.parse(Buffer.from(demande, "base64").toString());
  assert.equal(d.pathname, chemin);
  assert.equal(d.maximumSizeInBytes, TAILLE);
  assert.ok(d.validUntil > Date.now() && d.validUntil <= Date.now() + 3600e3);
  assert.ok(!j.includes(JETON));
});

test("publier, proposer, télécharger", async () => {
  assert.equal((await (await GET()).json()).windows, null);
  const { lien } = await publierVersion("0.2.0");
  const u = new URL(lien);
  assert.equal(u.pathname, "/windows/Ragoria_0.2.0_x64-setup.exe");
  assert.equal(u.searchParams.get("vercel-blob-signature"),
    crypto.createHmac("sha256", "cle-du-jour").update("operation=get\npathname=windows/Ragoria_0.2.0_x64-setup.exe").digest("base64url"));
  const etat = await (await GET()).json();
  assert.equal(etat.windows.version, "0.2.0");
  assert.equal(etat.windows.taille, TAILLE);
  const r = await demander();
  assert.equal(r.status, 200);
  const j = await r.json();
  assert.equal(j.version, "0.2.0");
  assert.match(j.url, /^https:\/\/essai\.private\.blob\.vercel-storage\.com\/windows\/Ragoria_0\.2\.0_x64-setup\.exe\?/);
});

test("une version publiée ne se remplace pas ; les anciennes sont effacées", async () => {
  await publierVersion("0.2.0");
  assert.equal((await publier({ etape: "ouvrir", version: "0.2.0", taille: TAILLE })).status, 409);
  assert.equal((await publier({ etape: "ouvrir", version: "0.1.9", taille: TAILLE })).status, 409);
  await publierVersion("0.3.0");
  assert.ok(blob.has("windows/Ragoria_0.2.0_x64-setup.exe"), "la version en cours de remplacement reste jusqu'à la suivante");
  await publierVersion("0.4.0");
  assert.ok(!blob.has("windows/Ragoria_0.2.0_x64-setup.exe"));
  assert.ok(blob.has("windows/derniere.json"));
});

test("un envoi incomplet n'est pas proposé", async () => {
  await publier({ etape: "ouvrir", version: "0.2.0", taille: TAILLE });
  blob.set("windows/Ragoria_0.2.0_x64-setup.exe", { taille: 1000 });
  assert.equal((await publier({ etape: "annoncer", version: "0.2.0", taille: TAILLE, sha256: SHA })).status, 422);
  assert.equal((await (await GET()).json()).windows, null);
});

test("au plafond du mois, le site s'arrête avant que Vercel ne coupe tout", async () => {
  await publierVersion("0.2.0");
  const jour = new Date().toISOString().slice(0, 10);
  for (let i = 0; i < 31; i++) blob.set(`telechargements/${jour}/windows-${i}.json`, "{}");
  const r = await demander();
  assert.equal(r.status, 503);
  assert.match((await r.json()).message, /Écrivez-nous/);
});

test("stockage suspendu : Windows fermé avec une phrase claire, Android toujours remis, rien de publié", async () => {
  await publierVersion("0.2.0");
  suspendu = true;
  try {
    const etat = await GET();
    assert.equal(etat.status, 200);
    const j = await etat.json();
    assert.equal(j.ferme, true);
    assert.equal(j.windows, null);
    const w = await demander();
    assert.equal(w.status, 503);
    assert.match((await w.json()).message, /fermé pour le moment/);
    const a = await POST(new Request("https://ragoria.vercel.app/api/telechargement", {
      method: "POST", headers: { "content-type": "application/json", origin: "https://ragoria.vercel.app" },
      body: JSON.stringify({ retour_id: "11111111-2222-4333-8444-555555555555", plateforme: "android" }),
    }));
    assert.equal(a.status, 200);
    assert.equal((await a.json()).url, "/android/ragoria-android.apk");
    await assert.rejects(publier({ etape: "ouvrir", version: "0.3.0", taille: TAILLE }));
  } finally {
    suspendu = false;
  }
  assert.equal((await demander()).status, 200);
});

test("l'ordre des versions est numérique", () => {
  assert.equal(comparer("0.10.0", "0.9.9"), 1);
  assert.equal(comparer("0.2.0", "0.2.0"), 0);
  assert.equal(comparer("1.0.0", "1.0.1"), -1);
});
