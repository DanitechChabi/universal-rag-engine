// Accès minimal à Vercel Blob par son API HTTP (même format que le kit officiel @vercel/blob) :
// aucune dépendance à installer. Clé : BLOB_READ_WRITE_TOKEN, créée par Vercel pour l'espace privé
// « ragoria-prospects » relié au projet (jamais dans le code).
const API = "https://vercel.com/api/blob";
const VERSION = "13";

function token() {
  const t = process.env.BLOB_READ_WRITE_TOKEN;
  if (!t) throw new Error("BLOB_READ_WRITE_TOKEN absent");
  return t;
}

function headers(extra = {}) {
  return { authorization: `Bearer ${token()}`, "x-api-version": VERSION, ...extra };
}

/** Écrit un fichier privé. */
export async function putPrivate(pathname, contenu, contentType = "application/json", { remplacer = false } = {}) {
  const r = await fetch(`${API}/?pathname=${encodeURIComponent(pathname)}`, {
    method: "PUT",
    headers: headers({
      "x-vercel-blob-access": "private", "x-content-type": contentType, "x-add-random-suffix": "0",
      ...(remplacer ? { "x-allow-overwrite": "1" } : {}),
    }),
    body: contenu,
  });
  if (!r.ok) throw new Error(`écriture Blob refusée (${r.status}) : ${(await r.text()).slice(0, 200)}`);
  return r.json();
}

/** Liste une page de fichiers sous un préfixe. */
export async function listPage(prefix, cursor) {
  const q = new URLSearchParams({ prefix, limit: "1000" });
  if (cursor) q.set("cursor", cursor);
  const r = await fetch(`${API}?${q}`, { headers: headers() });
  if (!r.ok) throw new Error(`liste Blob refusée (${r.status})`);
  return r.json(); // { blobs: [{ url, pathname, ... }], cursor, hasMore }
}

/** Le fichier existe-t-il exactement sous ce nom ? */
export async function exists(pathname) {
  const page = await listPage(pathname);
  return (page.blobs || []).some((b) => b.pathname === pathname);
}

/** Lit un fichier privé (JSON) à partir de son adresse renvoyée par la liste. */
export async function readPrivateJson(url) {
  const r = await fetch(url, { headers: { authorization: `Bearer ${token()}` } });
  if (!r.ok) return null;
  return r.json();
}
