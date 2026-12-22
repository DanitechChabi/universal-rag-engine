// Relais de connexion (ADR-0096) : parcours complet contre de faux fournisseurs et un faux Vercel Blob.
// Lancer : node --test site/tests/*.test.mjs
import assert from "node:assert/strict";
import crypto from "node:crypto";
import { beforeEach, test } from "node:test";

const blob = new Map();
let appels = [];
let reponse = () => ({ statut: 200, corps: {} });

const rep = (corps, statut = 200) => new Response(JSON.stringify(corps), { status: statut, headers: { "content-type": "application/json" } });
globalThis.fetch = async (url, init = {}) => {
  url = String(url);
  if (url.startsWith("https://vercel.com/api/blob")) {
    const u = new URL(url);
    if (init.method === "PUT") {
      const chemin = u.searchParams.get("pathname");
      assert.equal(init.headers["x-vercel-blob-access"], "private");
      if (blob.has(chemin)) return rep({ error: "exists" }, 400);
      blob.set(chemin, String(init.body));
      return rep({ pathname: chemin });
    }
    return rep({ blobs: [...blob.keys()].map((k) => ({ pathname: k, url: `mem://${k}` })) });
  }
  if (url.startsWith("mem://")) return rep(JSON.parse(blob.get(url.slice(6))));
  if (url.startsWith("https://essai.private.blob.vercel-storage.com/")) {
    const k = decodeURIComponent(new URL(url).pathname.slice(1));
    return blob.has(k) ? rep(JSON.parse(blob.get(k))) : rep({}, 404);
  }
  const corps = init.headers["content-type"] === "application/json" ? JSON.parse(init.body) : Object.fromEntries(new URLSearchParams(init.body));
  appels.push({ url, corps, headers: init.headers });
  const r = reponse(url, corps);
  return rep(r.corps, r.statut);
};

process.env.BLOB_READ_WRITE_TOKEN = "vercel_blob_rw_essai_faux";
const C = await import("../api/_connexion.js");
// Une seule fonction pour les quatre adresses : tout passe par elle, comme en ligne.
const relais = await import("../api/connexion/[etape].js");
const depart = relais, retour = relais.GET, jeton = relais.POST;
const liste = () => relais.GET(new Request("https://ragoria.vercel.app/api/connexion"));

const SITE = "https://ragoria.vercel.app";
const V = crypto.randomBytes(48).toString("base64url");
const ETAT = crypto.randomBytes(24).toString("base64url");
const FOURNISSEURS = ["MICROSOFT", "GOOGLE", "DROPBOX", "NOTION", "SLACK"];

beforeEach(() => {
  appels = [];
  for (const f of FOURNISSEURS) {
    process.env[`RAGORIA_CONNEXION_${f}_ID`] = `id-${f.toLowerCase()}`;
    process.env[`RAGORIA_CONNEXION_${f}_SECRET`] = f === "DROPBOX" ? "" : `secret-${f.toLowerCase()}`;
  }
});

const demande = (plus = {}) => new URLSearchParams({ service: "outlook", retour: "http://127.0.0.1:8123/api/v1/connexion/retour", defi: C.empreinte(V), etat: ETAT, ...plus });
const partir = (plus, entetes = {}) => depart.GET(new Request(`${SITE}/api/connexion/depart?${demande(plus)}`, { headers: entetes }));
const post = (corps) => jeton(new Request(`${SITE}/api/connexion/jeton`, { method: "POST", body: JSON.stringify(corps) }));
const revenir = (q) => retour(new Request(`${SITE}/api/connexion/retour?${new URLSearchParams(q)}`));

test("seuls les services déclarés sont proposés", async () => {
  process.env.RAGORIA_CONNEXION_GOOGLE_SECRET = "";
  process.env.RAGORIA_CONNEXION_SLACK_ID = "";
  const noms = (await (await liste()).json()).services.map((s) => s.id);
  assert.deepEqual(noms, ["outlook", "onedrive", "sharepoint", "dropbox", "notion"]);
  assert.equal((await partir({ service: "gmail" })).status, 503);
});

test("parcours complet pour chaque service : accord, billet, jeton, sans secret ni jeton dans une adresse", async () => {
  for (const service of Object.keys(C.SERVICES)) {
    const r = await partir({ service });
    assert.equal(r.status, 303, service);
    const accord = new URL(r.headers.get("location"));
    const q = accord.searchParams;
    const f = C.SERVICES[service].fournisseur;
    assert.equal(q.get("client_id"), `id-${f}`);
    assert.equal(q.get("redirect_uri"), `${SITE}/api/connexion/retour`);
    assert.ok(!accord.href.includes("secret-"), "le secret de l'application ne sort jamais");
    assert.ok(!accord.href.includes(ETAT) && !accord.href.includes(C.empreinte(V)), "l'état est scellé");
    const avecDefi = ["microsoft", "google", "dropbox"].includes(f);
    assert.equal(q.get("code_challenge_method"), avecDefi ? "S256" : null);
    assert.doesNotMatch(q.get("scope") || "", /write|send|modify|full|\.All .*ReadWrite/i, "lecture seule");

    const b = await revenir({ code: "code-du-fournisseur", state: q.get("state") });
    const chez = new URL(b.headers.get("location"));
    assert.equal(chez.origin + chez.pathname, "http://127.0.0.1:8123/api/v1/connexion/retour");
    assert.equal(chez.searchParams.get("etat"), ETAT);
    assert.ok(!chez.href.includes("code-du-fournisseur"), "le code est scellé dans le billet");
    assert.equal(appels.length, 0, "rien n'est demandé avant que l'installation présente son secret");

    reponse = () => ({ statut: 200, corps: { access_token: "a-1", refresh_token: "r-1", expires_in: 3600, scope: "x", id_token: "inutile", owner: { user: "inutile" }, ok: true } });
    const j = await post({ billet: chez.searchParams.get("billet"), verificateur: V });
    const corps = await j.json();
    assert.equal(j.status, 200);
    assert.deepEqual([corps.service, corps.access_token, corps.refresh_token], [service, "a-1", "r-1"]);
    assert.ok(!("id_token" in corps) && !("owner" in corps));
    const [a] = appels;
    assert.equal(a.corps.code, "code-du-fournisseur");
    if (avecDefi) assert.equal(C.empreinte(a.corps.code_verifier), q.get("code_challenge"));
    if (f === "notion" || f === "slack") assert.equal(a.headers.authorization, `Basic ${Buffer.from(`id-${f}:secret-${f}`).toString("base64")}`);
    if (f === "dropbox") assert.ok(!("client_secret" in a.corps), "Dropbox : l'identifiant public suffit");
    appels = [];
  }
});

test("billet volé, falsifié ou expiré : refusé sans appeler le fournisseur", async () => {
  const state = new URL((await partir()).headers.get("location")).searchParams.get("state");
  const billet = new URL((await revenir({ code: "c", state })).headers.get("location")).searchParams.get("billet");
  const autre = crypto.randomBytes(48).toString("base64url");
  assert.equal((await post({ billet, verificateur: autre })).status, 400);
  assert.equal((await post({ billet: `${billet.slice(0, -3)}AAA`, verificateur: V })).status, 400);
  assert.equal((await post({ billet: state, verificateur: V })).status, 400, "un état n'est pas un billet");
  const vrai = Date.now;
  Date.now = () => vrai() + (C.BILLET_S + 1) * 1000;
  assert.equal((await post({ billet, verificateur: V })).status, 400);
  Date.now = () => vrai() + (C.ETAT_S + 1) * 1000;
  assert.equal((await revenir({ code: "c", state })).status, 400);
  Date.now = vrai;
  assert.equal(appels.length, 0);
});

test("adresses de retour : jamais ailleurs que sur la page de retour d'un Ragoria", async () => {
  for (const mauvais of [
    "https://pirate.example/voler", "http://ragoria.exemple.fr/api/v1/connexion/retour", "https://a:b@ragoria.exemple.fr/api/v1/connexion/retour",
    "https://ragoria.exemple.fr/api/v1/connexion/retour?x=1", "javascript:alert(1)", "https://ragoria.exemple.fr/api/v1/connexion/retour#x", "",
  ]) assert.equal((await partir({ retour: mauvais })).status, 400, mauvais);
  for (const plus of [{ service: "toString" }, { service: "inconnu" }, { defi: "court" }, { etat: "é" }]) assert.equal((await partir(plus)).status, 400);
});

test("serveur inconnu : la personne voit l'adresse et confirme, une seule fois", async () => {
  const chez = { retour: "https://ged.exemple.fr/api/v1/connexion/retour" };
  const r = await partir(chez);
  const page = await r.text();
  assert.equal(r.status, 200);
  assert.match(page, /Relier Outlook à ce Ragoria/);
  assert.match(page, /ged\.exemple\.fr/);
  assert.match(r.headers.get("content-security-policy"), /default-src 'none'/);
  const confirmer = (origin) =>
    depart.POST(new Request(`${SITE}/api/connexion/depart`, { method: "POST", body: demande(chez).toString(), headers: { origin, host: "ragoria.vercel.app" } }));
  assert.equal((await confirmer("https://pirate.example")).status, 400);
  const ok = await confirmer(SITE);
  assert.match(ok.headers.get("location"), /^https:\/\/login\.microsoftonline\.com\/common\//);
  const cookie = ok.headers.get("set-cookie");
  assert.match(cookie, /^__Host-ragoria-connexion=.*Secure; HttpOnly; SameSite=Lax$/);
  assert.equal((await partir(chez, { cookie: cookie.split(";")[0] })).status, 303, "déjà confirmé : plus de question");
  assert.equal((await partir({ retour: "https://autre.exemple.fr/api/v1/connexion/retour" }, { cookie: cookie.split(";")[0] })).status, 200);
  assert.equal((await partir({ retour: "https://ragoria-demo.vercel.app/api/v1/connexion/retour" })).status, 303, "serveur d'Archivexa");
});

test("refus de la personne et accord réservé à l'administrateur : dits clairement au Ragoria", async () => {
  const state = new URL((await partir()).headers.get("location")).searchParams.get("state");
  const vers = async (q) => new URL((await revenir({ state, ...q })).headers.get("location")).searchParams;
  assert.equal((await vers({ error: "access_denied" })).get("erreur"), "refus");
  assert.equal((await vers({ error: "access_denied", error_description: "AADSTS90094: admin" })).get("erreur"), "administrateur");
  assert.equal((await vers({})).get("erreur"), "refus");
  assert.equal((await revenir({ code: "c", state: "x".repeat(60) })).status, 400);
});

test("rafraîchissement : nouveau jeton rendu ; accord retiré distingué d'une panne", async () => {
  reponse = (url, c) => ({ statut: 200, corps: { access_token: "a-2", refresh_token: "r-2", expires_in: 3599, recu: c.refresh_token } });
  const r = await post({ service: "onedrive", refresh_token: "r-1" });
  assert.deepEqual(await r.json(), { access_token: "a-2", refresh_token: "r-2", expires_in: 3599 });
  assert.deepEqual(appels[0].corps, { grant_type: "refresh_token", refresh_token: "r-1", client_id: "id-microsoft", client_secret: "secret-microsoft" });
  reponse = () => ({ statut: 400, corps: { error: "invalid_grant" } });
  const refuse = await post({ service: "onedrive", refresh_token: "r-1" });
  assert.deepEqual([refuse.status, (await refuse.json()).erreur], [400, "refuse"]);
  for (const statut of [429, 503]) {
    reponse = () => ({ statut, corps: { error: "temporairement" } });
    assert.equal((await post({ service: "gmail", refresh_token: "r" })).status, 502);
  }
  assert.equal((await post({ service: "inconnu", refresh_token: "r" })).status, 400);
  assert.equal((await post({ service: "onedrive" })).status, 400);
});

test("la clé du relais est tirée une seule fois et gardée dans l'espace privé", () => {
  assert.deepEqual([...blob.keys()], ["connexion/cle.json"]);
  assert.equal(Buffer.from(JSON.parse(blob.get("connexion/cle.json")).cle, "base64").length, 32);
});

test("adresses du relais : services, étape inconnue, mauvaise méthode", async () => {
  const lire = (chemin, init) => relais[init?.method || "GET"](new Request(`${SITE}${chemin}`, init));
  assert.equal((await lire("/api/connexion")).status, 200);
  assert.equal((await lire("/api/connexion/services?etape=services")).status, 200);
  assert.equal((await lire("/api/connexion/autre")).status, 404);
  assert.equal((await lire("/api/connexion/constructor")).status, 404);
  assert.equal((await lire("/api/connexion/retour", { method: "POST", body: "" })).status, 405);
  assert.equal((await lire("/api/connexion/jeton")).status, 405);
});

test("le site garde douze fonctions au plus (limite de l'offre Vercel)", async () => {
  const { readdir } = await import("node:fs/promises");
  const fichiers = await readdir(new URL("../api/", import.meta.url), { recursive: true });
  const fonctions = fichiers.filter((f) => f.endsWith(".js") && !f.split("/").some((m) => m.startsWith("_")));
  assert.ok(fonctions.length <= 12, `${fonctions.length} fonctions : ${fonctions.join(", ")}`);
});
