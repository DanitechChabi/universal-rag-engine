// Compteurs : lecture directe par le nom, sans liste (l'offre gratuite de Vercel les compte à part).
import assert from "node:assert/strict";
import { test } from "node:test";
import { blobStore, StockageFerme } from "../api/_lib/compteurs.js";

test("un compteur se lit par son nom, sans liste", async () => {
  process.env.BLOB_READ_WRITE_TOKEN = "vercel_blob_rw_essai_faux";
  const appels = [];
  globalThis.fetch = async (url, init) => {
    appels.push(String(url));
    assert.equal(init.headers.authorization, "Bearer vercel_blob_rw_essai_faux");
    return url.includes("connu") ? new Response(JSON.stringify({ n: 12 })) : new Response("{}", { status: 404 });
  };
  assert.equal(await blobStore.lire("quota/2026-12/connu"), 12);
  assert.equal(await blobStore.lire("quota/2026-12/absent"), null);
  assert.deepEqual(appels, ["connu", "absent"].map((n) => `https://essai.private.blob.vercel-storage.com/quota/2026-12/${n}.json?cache=0`));
});

test("espace suspendu : un compteur vaut zéro, une lecture sûre le dit", async () => {
  process.env.BLOB_READ_WRITE_TOKEN = "vercel_blob_rw_essai_faux";
  let statut = 403;
  globalThis.fetch = async () => new Response("{}", { status: statut });
  assert.equal(await blobStore.lire("quota/x"), null);
  await assert.rejects(blobStore.lire("partages/x", { sur: true }), StockageFerme);
  statut = 404;
  assert.equal(await blobStore.lire("partages/x", { sur: true }), null);
});
