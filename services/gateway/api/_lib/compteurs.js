// Compteurs de la passerelle dans un espace Vercel Blob privé (« ragoria-ia », clé BLOB_READ_WRITE_TOKEN
// créée par Vercel). Lecture-écriture simple : un léger dépassement de quota est possible en cas de
// demandes simultanées, sans conséquence. Aucun contenu de question ni de réponse n'y est écrit.
const API = "https://vercel.com/api/blob";

function entetes(extra = {}) {
  return { authorization: `Bearer ${process.env.BLOB_READ_WRITE_TOKEN}`, "x-api-version": "13", ...extra };
}

export const blobStore = {
  async lire(cle) {
    const q = new URLSearchParams({ prefix: `${cle}.json`, limit: "1" });
    const r = await fetch(`${API}?${q}`, { headers: entetes() });
    if (!r.ok) return null;
    const b = ((await r.json()).blobs || []).find((x) => x.pathname === `${cle}.json`);
    if (!b) return null;
    const v = await fetch(b.url, { headers: { authorization: `Bearer ${process.env.BLOB_READ_WRITE_TOKEN}` }, cache: "no-store" });
    return v.ok ? (await v.json()).n : null;
  },
  async ecrire(cle, n) {
    await fetch(`${API}/?pathname=${encodeURIComponent(`${cle}.json`)}`, {
      method: "PUT",
      headers: entetes({ "x-vercel-blob-access": "private", "x-content-type": "application/json",
                         "x-allow-overwrite": "1", "x-cache-control-max-age": "0" }),
      body: JSON.stringify({ n }),
    });
  },
};
