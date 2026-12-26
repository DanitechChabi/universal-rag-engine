// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Téléchargement (ADR-0102) : installateur Windows lu dans le dépôt public GitHub, fiche gardée si le stockage répond.
import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";
import { fiches, panne, repondre } from "./faux-stockage.mjs";

const DEPOT = "https://github.com/DanitechChabi/ragoria-telechargements/releases";
const VERSION = { version: "0.3.1", taille: 253_538_268, sha256: "a".repeat(64), date: "2026-12-22" };
const VISITEUR = "11111111-2222-4333-8444-555555555555";
let github, lectures;

globalThis.fetch = async (url, init = {}) => {
  const garde = repondre(url, init);
  if (garde) return garde;
  assert.equal(String(url), `${DEPOT}/latest/download/version.json`);
  assert.equal(init.headers, undefined, "rien sur le visiteur n'est envoyé à GitHub");
  lectures += 1;
  if (github instanceof Error) throw github;
  return typeof github === "number" ? new Response("Not Found", { status: github }) : new Response(JSON.stringify(github));
};
process.env.RAGORIA_DOWNLOAD_URL = "https://ancien.exemple/Ragoria_0.1.0.exe"; // réglage d'autrefois : ne doit plus rien donner
const { GET, POST } = await import("../api/telechargement.js");
const { oublier } = await import("../api/_installateur.js");
const { rouvrir } = await import("../api/_stockage.js");

const demander = (corps) => POST(new Request("https://ragoria.vercel.app/api/telechargement", {
  method: "POST", headers: { "content-type": "application/json", "x-vercel-ip-city": "Porto-Novo" }, body: JSON.stringify(corps),
}));
const FORMULAIRE = { nom: "Awa Sossou", email: "awa@example.com", organisation: "Cabinet Akpo", profil: "Avocat ou juriste", pays: "Bénin",
  usage: "Retrouver nos contrats", consentement: true, ouvert_depuis_ms: 9000 };

beforeEach(() => {
  fiches.clear();
  panne.active = false;
  github = VERSION;
  lectures = 0;
  oublier();
  rouvrir();
});

async function sansJournal(faire) {
  const journal = console.error;
  console.error = () => {};
  try {
    return await faire();
  } finally {
    console.error = journal;
  }
}

test("la dernière version publiée est proposée, son lien mène au dépôt public", async () => {
  const j = await (await GET()).json();
  assert.deepEqual(j.windows, VERSION);
  const r = await demander({ ...FORMULAIRE, plateforme: "windows" });
  assert.equal(r.status, 200, await r.clone().text());
  const corps = await r.json();
  assert.equal(corps.url, `${DEPOT}/download/v0.3.1/Ragoria_0.3.1_x64-setup.exe`);
  const fiche = fiches.get(`prospects/${corps.id}`);
  assert.deepEqual([fiche.nom, fiche.version, fiche.plateforme, fiche.ville_detectee], ["Awa Sossou", "0.3.1", "windows", "Porto-Novo"]);
  assert.equal(lectures, 1, "GitHub n'est pas redemandé à chaque visiteur");
});

test("visiteur déjà enregistré : le téléchargement est tracé, sans redemander le formulaire", async () => {
  assert.equal((await demander({ retour_id: VISITEUR, plateforme: "windows" })).status, 200);
  const [[cle, trace]] = [...fiches];
  assert.match(cle, /^telechargements\/\d{4}-\d\d-\d\d\//);
  assert.equal(trace.prospect, VISITEUR);
  assert.equal((await demander({ retour_id: "../../autre", plateforme: "windows" })).status, 400);
});

test("formulaire incomplet : refusé, rien n'est gardé", async () => {
  const r = await demander({ ...FORMULAIRE, email: "awa" });
  assert.deepEqual([r.status, (await r.json()).champ, fiches.size], [400, "email", 0]);
});

test("rien de publié, réponse illisible ou GitHub en panne : Windows fermé avec une phrase claire, Android toujours remis", () => sansJournal(async () => {
  for (const cas of [404, 500, new TypeError("fetch failed"), { version: "0.3.1; rm", taille: 2e8, sha256: "a".repeat(64) }, { ...VERSION, sha256: "?" }]) {
    github = cas;
    oublier();
    const j = await (await GET()).json();
    assert.deepEqual([j.windows, j.ferme], [null, true]);
    const w = await demander({ retour_id: VISITEUR, plateforme: "windows" });
    assert.equal(w.status, 503);
    assert.match((await w.json()).message, /fermé pour le moment/);
    const a = await demander({ retour_id: VISITEUR, plateforme: "android" });
    assert.equal((await a.json()).url, "/android/ragoria-android.apk");
  }
}));

test("stockage en panne : la fiche est perdue, le téléchargement ne l'est pas", () => sansJournal(async () => {
  panne.active = true;
  const r = await demander({ ...FORMULAIRE, plateforme: "windows" });
  assert.equal(r.status, 200);
  assert.match((await r.json()).url, /^https:\/\/github\.com\//);
  assert.equal(fiches.size, 0);
}));
