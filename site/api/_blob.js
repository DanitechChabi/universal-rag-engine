// Accès minimal à Vercel Blob par son API HTTP (même format que le kit officiel @vercel/blob) :
// aucune dépendance à installer. Clé : BLOB_READ_WRITE_TOKEN, créée par Vercel pour l'espace privé
// « ragoria-prospects » relié au projet (jamais dans le code).
import crypto from "node:crypto";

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

const magasin = () => token().split("_")[3] || "";
const adresse = (pathname) => `https://${magasin()}.private.blob.vercel-storage.com/${pathname.split("/").map(encodeURIComponent).join("/")}`;

/** Lit un fichier privé (JSON) par son nom ; null s'il n'existe pas. Lecture directe : l'offre gratuite de
 *  Vercel compte à part les listes, cinq fois plus limitées. « cache=0 » : toujours la dernière version. */
export async function lirePrive(pathname) {
  const r = await fetch(`${adresse(pathname)}?cache=0`, { headers: { authorization: `Bearer ${token()}` } });
  if (r.status === 404) return null;
  if (!r.ok) throw new Error(`lecture Blob refusée (${r.status})`);
  return r.json();
}

/** Le fichier (JSON) existe-t-il exactement sous ce nom ? */
export async function exists(pathname) {
  return (await lirePrive(pathname)) !== null;
}

/** Supprime des fichiers par leur adresse. */
export async function supprimer(urls) {
  if (!urls.length) return;
  const r = await fetch(`${API}/delete`, { method: "POST", headers: headers({ "content-type": "application/json" }), body: JSON.stringify({ urls }) });
  if (!r.ok) throw new Error(`suppression Blob refusée (${r.status})`);
}

/** Jeton d'envoi limité à un seul fichier, une taille et une durée (même calcul que le kit officiel). */
export function jetonEnvoi(pathname, taille, duree_s) {
  const demande = Buffer.from(JSON.stringify({
    pathname, maximumSizeInBytes: taille, addRandomSuffix: false, allowOverwrite: true, validUntil: Date.now() + duree_s * 1000,
  })).toString("base64");
  const sceau = crypto.createHmac("sha256", token()).update(demande).digest("hex");
  return `vercel_blob_client_${magasin()}_${Buffer.from(`${sceau}.${demande}`).toString("base64")}`;
}

/** Adresse de téléchargement signée d'un fichier privé, valable quelques minutes ou heures. */
export async function lienSigne(pathname, duree_s) {
  const r = await fetch(`${API}/signed-token`, {
    method: "POST", headers: headers({ "content-type": "application/json" }),
    body: JSON.stringify({ pathname, operations: ["get"], validUntil: Date.now() + duree_s * 1000 }),
  });
  if (!r.ok) throw new Error(`signature Blob refusée (${r.status})`);
  const { clientSigningToken, delegationToken } = await r.json();
  const signature = crypto.createHmac("sha256", clientSigningToken).update(`operation=get\npathname=${pathname}`).digest("base64url");
  return `${adresse(pathname)}?${new URLSearchParams({ "vercel-blob-delegation": delegationToken, "vercel-blob-signature": signature })}`;
}

/** Lit un fichier privé (JSON) à partir de son adresse renvoyée par la liste. */
export async function readPrivateJson(url) {
  const r = await fetch(url, { headers: { authorization: `Bearer ${token()}` } });
  if (!r.ok) return null;
  return r.json();
}
