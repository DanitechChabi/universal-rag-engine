// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Ancien espace Vercel Blob du site, suspendu le 22 décembre 2026 (offre gratuite dépassée) et rouvert par Vercel un mois
// plus tard. Les fiches des visiteurs qu'il contient sont recopiées à la première exportation qui suit sa réouverture.
// À retirer ensuite, avec la variable BLOB_READ_WRITE_TOKEN (ADR-0102).
import { finVisiteur } from "./_prospects.js";
import { ecrire, lire, lister } from "./_rangement.js";

const FAIT = "reprise/prospects";

/** Nombre de fiches reprises ; null tant que l'ancien espace est fermé. */
export async function reprendreProspects() {
  const jeton = process.env.BLOB_READ_WRITE_TOKEN;
  if (!jeton || (await lire(FAIT))) return 0;
  const entetes = { authorization: `Bearer ${jeton}`, "x-api-version": "13" };
  let nombre = 0;
  let curseur;
  do {
    const q = new URLSearchParams({ prefix: "prospects/", limit: "1000", ...(curseur ? { cursor: curseur } : {}) });
    const r = await fetch(`https://vercel.com/api/blob?${q}`, { headers: entetes });
    if (!r.ok) return null;
    const page = await r.json();
    for (const b of page.blobs || []) {
      const f = await fetch(b.url, { headers: { authorization: entetes.authorization } });
      if (!f.ok) return null; // reprise la prochaine fois, sans doublon : chaque fiche garde son nom
      const fiche = await f.json();
      if (await ecrire(b.pathname.replace(/\.json$/, ""), fiche, { neuf: true, ...finVisiteur(fiche.date) })) nombre += 1;
    }
    curseur = page.hasMore ? page.cursor : undefined;
  } while (curseur);
  await ecrire(FAIT, { nombre, date: new Date().toISOString() });
  return nombre;
}

/** Les fiches d'avant le 2 janvier 2027 n'avaient pas de date de fin : elles la reçoivent une fois, comptée depuis leur création. */
export async function daterAnciennes() {
  if (await lire("reprise/durees")) return 0;
  const fiches = [...(await lister("prospects/")), ...(await lister("telechargements/"))];
  await Promise.all(fiches.map(({ cle, valeur }) => ecrire(cle, valeur, finVisiteur(valeur.date))));
  await ecrire("reprise/durees", { nombre: fiches.length, date: new Date().toISOString() });
  return fiches.length;
}
