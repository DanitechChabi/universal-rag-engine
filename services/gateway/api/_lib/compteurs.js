// Compteurs de la passerelle dans un espace Vercel Blob privé (« ragoria-ia », clé BLOB_READ_WRITE_TOKEN
// créée par Vercel). Lecture-écriture simple : un léger dépassement de quota est possible en cas de
// demandes simultanées, sans conséquence. Aucun contenu de question ni de réponse n'y est écrit.
const API = "https://vercel.com/api/blob";

function entetes(extra = {}) {
  return { authorization: `Bearer ${process.env.BLOB_READ_WRITE_TOKEN}`, "x-api-version": "13", ...extra };
}

/** L'espace de stockage refuse de répondre (offre gratuite dépassée, panne) : on ne sait pas si le nom existe. */
export class StockageFerme extends Error {}

export const blobStore = {
  /** null si le nom n'existe pas. « sur » : lève StockageFerme si l'espace ne répond pas, au lieu de null.
   *  Un compteur illisible vaut zéro (les questions continuent) ; une page partagée illisible n'est pas une page absente. */
  async lire(cle, { sur = false } = {}) {
    // Lecture directe par le nom : l'offre gratuite de Vercel compte à part les listes, cinq fois plus
    // limitées (2 000 par mois). « cache=0 » : toujours la dernière valeur écrite.
    const magasin = (process.env.BLOB_READ_WRITE_TOKEN || "").split("_")[3] || "";
    const v = await fetch(`https://${magasin}.private.blob.vercel-storage.com/${cle.split("/").map(encodeURIComponent).join("/")}.json?cache=0`,
      { headers: { authorization: `Bearer ${process.env.BLOB_READ_WRITE_TOKEN}` }, cache: "no-store" });
    if (sur && !v.ok && v.status !== 404) throw new StockageFerme(`lecture refusée (${v.status})`);
    return v.ok ? (await v.json()).n : null;
  },
  async ecrire(cle, n) {
    const r = await fetch(`${API}/?pathname=${encodeURIComponent(`${cle}.json`)}`, {
      method: "PUT",
      headers: entetes({ "x-vercel-blob-access": "private", "x-content-type": "application/json",
                         "x-allow-overwrite": "1", "x-cache-control-max-age": "0" }),
      body: JSON.stringify({ n }),
    });
    return r.ok;
  },
};
