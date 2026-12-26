// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Stockage en ligne (ADR-0102) : identité, demandes groupées, pannes, reprise de l'ancien espace Vercel Blob.
import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";
import { lireAncien, rouvrirAncien } from "../api/_lib/ancien.js";
import { magasin, StockageFerme } from "../api/_lib/magasin.js";
import { rouvrir } from "../api/_lib/stockage.js";

const CONTEXTE = Symbol.for("@vercel/request-context");
const STOCKAGE = "https://mkbjzrrjpgancpdaqjhd.supabase.co/functions/v1/stockage";
let fiches, demandes, statut, ancien, statutAncien, lecturesAncien;

/** Fausse fonction Supabase : même forme de demande et de réponse que services/stockage. */
globalThis.fetch = async (url, init) => {
  if (String(url).startsWith("https://essai.private.blob.vercel-storage.com/")) {
    lecturesAncien += 1;
    assert.equal(init.headers.authorization, "Bearer vercel_blob_rw_essai_faux");
    const cle = decodeURIComponent(new URL(url).pathname.slice(1)).replace(/\.json$/, "");
    if (statutAncien !== 200) return new Response("{}", { status: statutAncien });
    return ancien.has(cle) ? new Response(JSON.stringify({ n: ancien.get(cle) })) : new Response("{}", { status: 404 });
  }
  assert.equal(url, STOCKAGE);
  assert.equal(init.headers.authorization, "Bearer jeton-de-vercel");
  const { operations } = JSON.parse(init.body);
  demandes.push(operations);
  if (statut === "coupure") throw new TypeError("fetch failed");
  if (statut !== 200) return new Response("{}", { status: statut });
  return new Response(JSON.stringify({ resultats: operations.map((o) => {
    if (o.op === "lire") return o.cle.includes("trop") ? { plein: true } : { valeur: fiches.get(o.cle) ?? null };
    if (o.op === "ecrire") { if (!(o.neuf && fiches.has(o.cle))) fiches.set(o.cle, o.valeur); return { ecrit: true }; }
    if (o.op === "ajouter") { fiches.set(o.cle, (fiches.get(o.cle) || 0) + 1); return { valeur: fiches.get(o.cle) }; }
    return {};
  }) }));
};

beforeEach(() => {
  fiches = new Map();
  ancien = new Map();
  demandes = [];
  lecturesAncien = 0;
  statut = statutAncien = 200;
  delete process.env.BLOB_READ_WRITE_TOKEN;
  globalThis[CONTEXTE] = { get: () => ({ headers: { "x-vercel-oidc-token": "jeton-de-vercel" } }) };
  rouvrir();
  rouvrirAncien();
});

test("les demandes du même instant partent ensemble, chacune reçoit sa réponse", async () => {
  fiches.set("a", 1).set("b", "deux");
  assert.deepEqual(await Promise.all([magasin.lire("a"), magasin.lire("b"), magasin.lire("c"), magasin.ajouter("n", { fin: 9 })]), [1, "deux", null, 1]);
  assert.equal(demandes.length, 1);
  assert.deepEqual(demandes[0].at(-1), { op: "ajouter", cle: "n", fin: 9 });
  await Promise.all(Array.from({ length: 120 }, (_, i) => magasin.lire(`x${i}`)));
  assert.deepEqual(demandes.slice(1).map((d) => d.length), [50, 50, 20], "jamais plus que ce que la base accepte");
});

test("une page garde sa date de fin et ce qui la remplace ; le texte abîmé est réparé avant l'envoi", async () => {
  assert.equal(await magasin.ecrire("partages/x", { contenu: "abc", fin: 50 }, { fin: 50, ensuite: { arret: "fin" } }), true);
  assert.deepEqual(demandes[0], [{ op: "ecrire", cle: "partages/x", valeur: { contenu: "abc", fin: 50 }, fin: 50, ensuite: { arret: "fin" } }]);
  await magasin.ecrire("nom", "Ami\0na \ud83d");
  assert.equal(fiches.get("nom"), "Amina \ufffd");
});

test("sans identité Vercel (poste de travail), rien ne part", async () => {
  globalThis[CONTEXTE] = undefined;
  assert.equal(await magasin.lire("quota/x"), null);
  await assert.rejects(magasin.lire("partages/x", { sur: true }), StockageFerme);
  assert.equal(demandes.length, 0);
});

test("en panne : un compteur vaut zéro, une lecture sûre le dit, une écriture ne ment pas", async () => {
  const journal = console.error;
  console.error = () => {};
  try {
    for (const s of [401, 402, 503, "coupure"]) {
      rouvrir();
      statut = s;
      assert.equal(await magasin.lire("quota/x"), null);
      rouvrir();
      await assert.rejects(magasin.lire("partages/x", { sur: true }), StockageFerme);
      rouvrir();
      assert.equal(await magasin.ecrire("partages/x", {}), false);
      rouvrir();
      assert.equal(await magasin.ajouter("quota/x", { fin: 1 }), null);
    }
  } finally {
    console.error = journal;
  }
  rouvrir();
  statut = 200;
  await assert.rejects(magasin.lire("partages/trop-lue", { sur: true }), StockageFerme, "plafond du mois");
});

test("après une panne, les visiteurs suivants n'attendent pas ; puis tout revient", async () => {
  statut = "coupure";
  await magasin.lire("a");
  await magasin.lire("a");
  assert.equal(demandes.length, 1);
  statut = 200;
  fiches.set("a", 5);
  rouvrir();
  assert.equal(await magasin.lire("a"), 5);
});

test("ancien espace : un lien déjà envoyé est repris une fois ; tant qu'il est fermé, on ne dit pas « inconnu »", async () => {
  process.env.BLOB_READ_WRITE_TOKEN = "vercel_blob_rw_essai_faux";
  ancien.set("partages/vieux", { contenu: "abc", fin: 99 }).set("config/recherche", "chiffré");
  statutAncien = 403;
  await assert.rejects(magasin.lire("partages/vieux", { sur: true }), StockageFerme);
  await assert.rejects(magasin.lire("partages/vieux", { sur: true }), StockageFerme);
  assert.equal(lecturesAncien, 1, "un espace fermé n'est pas redemandé à chaque visite");
  assert.equal(await magasin.lire("config/recherche"), null);
  rouvrirAncien();
  statutAncien = 200;
  assert.deepEqual(await magasin.lire("partages/vieux", { sur: true }), { contenu: "abc", fin: 99 });
  assert.deepEqual(demandes.at(-1), [{ op: "ecrire", cle: "partages/vieux", valeur: { contenu: "abc", fin: 99 }, neuf: true, fin: 99, ensuite: { arret: "fin" } }]);
  assert.equal(await magasin.lire("config/recherche"), "chiffré");
  assert.equal(lecturesAncien, 3);
  await magasin.lire("partages/vieux", { sur: true });
  assert.equal(lecturesAncien, 3, "repris : l'ancien espace n'est plus lu");
  assert.equal(await magasin.lire("partages/jamais", { sur: true }), null);
  assert.equal(await magasin.lire("quota/x"), null);
  assert.equal(lecturesAncien, 4, "les compteurs ne sont pas cherchés dans l'ancien espace");
  delete process.env.BLOB_READ_WRITE_TOKEN;
  assert.equal(await lireAncien("partages/vieux"), null);
});

test("ménage quotidien demandé par Vercel seulement ; une panne ne casse pas l'état public", async () => {
  const { GET } = await import("../api/v1/etat.js");
  await GET(new Request("https://p.exemple/api/v1/etat"));
  assert.ok(!demandes.flat().some((o) => o.op === "menage"));
  const cron = () => GET(new Request("https://p.exemple/api/v1/etat", { headers: { "user-agent": "vercel-cron/1.0" } }));
  assert.equal((await cron()).status, 200);
  assert.ok(demandes.flat().some((o) => o.op === "menage"));
  const journal = console.error;
  console.error = () => {};
  statut = 503;
  assert.equal((await cron()).status, 200);
  console.error = journal;
});
