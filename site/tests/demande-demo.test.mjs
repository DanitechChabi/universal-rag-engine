// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Accès à la démonstration (ADR-0037, ADR-0102) : compte ouvert, limites, stockage en panne, export et reprise des fiches.
import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";
import { fiches, fins, panne, repondre } from "./faux-stockage.mjs";

const SERVEUR = "https://demo.exemple";
let comptes, ancien, statutAncien, espaces;
const rep = (corps, status = 200) => new Response(status === 204 ? null : JSON.stringify(corps), { status });

/** Faux serveur Ragoria de démonstration et ancien espace Vercel Blob. */
globalThis.fetch = async (url, init = {}) => {
  url = String(url);
  const garde = repondre(url, init);
  if (garde) return garde;
  if (url.startsWith("https://vercel.com/api/blob")) {
    if (statutAncien !== 200) return rep({}, statutAncien);
    return rep({ blobs: [...ancien.keys()].map((k) => ({ pathname: k, url: `https://ancien.exemple/${k}` })), hasMore: false });
  }
  if (url.startsWith("https://ancien.exemple/")) return rep(ancien.get(url.slice(23)));
  assert.ok(url.startsWith(`${SERVEUR}/api/v1`), `appel inattendu : ${url}`);
  const chemin = `${init.method || "GET"} ${url.slice(SERVEUR.length + 7)}`;
  if (chemin === "GET /admin/health") return rep({});
  if (chemin === "POST /auth/site-demo") return rep({ access_token: "jeton" });
  if (chemin === "POST /users") {
    comptes.push(JSON.parse(init.body));
    return rep({ id: `u${comptes.length}`, welcome: "queued" }, 201);
  }
  if (chemin === "GET /groups") return rep({ items: [{ id: "g", name: "Démonstration", members: comptes.slice(0, -1).map((_, i) => `u${i + 1}`).concat(comptes.length ? [`u${comptes.length}`] : []) }] });
  if (chemin === "POST /auth/entry-tickets") return rep({ ticket: "entree-unique" }, 201);
  if (chemin === "GET /spaces") return rep({ items: espaces });
  if (/^PUT \/spaces\/\w+\/grants$/.test(chemin)) {
    espaces.find((x) => x.id === chemin.split("/")[2]).grants = JSON.parse(init.body);
    return rep(null, 204);
  }
  if (chemin === "GET /users") return rep({ items: [] });
  throw new Error(`appel inattendu : ${chemin}`);
};

process.env.RAGORIA_DEMO_URL = SERVEUR;
process.env.PROSPECTS_PASSWORD = "mot-de-passe-essai";
const { POST, GET } = await import("../api/demande-demo.js");
const { GET: exporter } = await import("../api/prospects.js");
const { rouvrir } = await import("../api/_stockage.js");

const demander = (n, ip = "203.0.113.7") => POST(new Request("https://ragoria.vercel.app/api/demande-demo", {
  method: "POST", headers: { "content-type": "application/json", "x-forwarded-for": ip },
  body: JSON.stringify({ nom: "Awa Sossou", email: `awa${n}@example.com`, organisation: "Cabinet Akpo", profil: "Avocat ou juriste", pays: "Bénin",
    usage: "Retrouver nos contrats", consentement: true, ouvert_depuis_ms: 9000 }),
}));
const csv = async () => {
  const r = await exporter(new Request("https://ragoria.vercel.app/api/prospects", { headers: { authorization: `Basic ${btoa("admin:mot-de-passe-essai")}` } }));
  return { r, texte: await r.text(), nom: r.headers.get("content-disposition") };
};

beforeEach(() => {
  fiches.clear();
  fins.clear();
  comptes = [];
  espaces = [];
  ancien = new Map();
  statutAncien = 200;
  panne.active = false;
  delete process.env.BLOB_READ_WRITE_TOKEN;
  rouvrir();
});

test("un accès est ouvert ; les traces ne contiennent ni mot de passe ni adresse IP, et prennent fin seules", async () => {
  const r = await demander(1);
  assert.ok(r.status === 200 || r.status === 201, await r.clone().text());
  const { login } = comptes[0];
  const tout = JSON.stringify([...fiches]);
  assert.ok(tout.includes(login) && !tout.includes(comptes[0].password) && !tout.includes("203.0.113.7"));
  const email = [...fiches.keys()].find((k) => k.startsWith("demo/emails/"));
  assert.deepEqual([fiches.get(email).login, fiches.get(email).serveur], [login, SERVEUR]);
  for (const k of fiches.keys()) if (/^demo\/(ip|emails|menage)\//.test(k)) assert.ok(fins.get(k) > Date.now() / 1000, k);
});

test("même adresse électronique, puis trop de demandes d'une même connexion : refusées", async () => {
  for (const n of [1, 2, 3]) assert.ok((await demander(n)).ok);
  assert.equal((await demander(4)).status, 429);
  assert.equal((await demander(1, "198.51.100.2")).status, 409);
  assert.ok((await demander(4, "198.51.100.2")).ok);
  assert.equal(comptes.length, 4);
});

test("stockage en panne : aucun compte n'est ouvert, le visiteur le sait", async () => {
  const journal = console.error;
  console.error = () => {};
  panne.active = true;
  const r = await demander(1);
  console.error = journal;
  assert.deepEqual([r.status, comptes.length], [503, 0]);
  assert.match((await r.json()).message, /fermés pour le moment/);
});

test("export : toutes les fiches, puis les anciennes dès que Vercel les rend, une seule fois", async () => {
  process.env.BLOB_READ_WRITE_TOKEN = "vercel_blob_rw_essai_faux";
  for (const n of [1, 2, 3]) await demander(n);
  ancien.set("prospects/vieille.json", { id: "vieille", nom: "Koffi Ancien", email: "koffi@example.com", date: "2026-12-01T00:00:00Z" });
  statutAncien = 403;
  let e = await csv();
  assert.equal(e.texte.split("\r\n").length, 4);
  assert.match(e.nom, /sans-les-fiches-anciennes\.csv/);
  statutAncien = 200;
  e = await csv();
  assert.match(e.texte, /Koffi Ancien/);
  assert.match(e.nom, /\d\d\.csv/);
  ancien.set("prospects/apres.json", { id: "apres", nom: "Jamais relu" });
  assert.doesNotMatch((await csv()).texte, /Jamais relu/);
  panne.active = true;
  const journal = console.error;
  console.error = () => {};
  assert.equal((await csv()).r.status, 503);
  console.error = journal;
});

const visiteurs = { principal_type: "group", principal_id: "g", name: "Démonstration" };
const juristes = { principal_type: "group", principal_id: "j", name: "Juristes" };

test("un serveur qui ouvrait ses dossiers aux visiteurs : accès retirés avant d'ouvrir le compte, les autres gardés", async () => {
  espaces = [{ id: "s1", name: "Documents", grants: [visiteurs, juristes] }, { id: "s2", name: "Direction", grants: [juristes] }];
  assert.ok((await demander(1)).ok);
  assert.deepEqual(espaces.map((x) => x.grants.map((g) => g.principal_id)), [["j"], ["j"]]);
});

test("ouvrir l'adresse suffit à fermer, une fois par heure au plus", async () => {
  espaces = [{ id: "s1", name: "Documents", grants: [visiteurs] }];
  assert.equal((await GET()).status, 405);
  assert.deepEqual(espaces[0].grants, []);
  espaces[0].grants = [visiteurs];
  await GET();
  assert.equal(espaces[0].grants.length, 1);
});

test("dès que la bibliothèque publique existe, l'administrateur décide seul de ce qu'il ouvre", async () => {
  espaces = [{ id: "s1", name: "Bibliothèque", grants: [visiteurs] }, { id: "s2", name: "Exemples", grants: [visiteurs] }];
  assert.ok((await demander(1)).ok);
  assert.ok(espaces.every((x) => x.grants.length === 1));
});
