// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Ancien espace Vercel Blob de la passerelle, suspendu le 22 décembre 2026 (offre gratuite dépassée). Vercel le rouvre
// un mois plus tard : ce qui n'existe que là (liens déjà envoyés, réglages de la page /admin) est repris à la première
// lecture. À retirer avec la variable BLOB_READ_WRITE_TOKEN une fois la reprise faite (ADR-0102).
import { StockageFerme } from "./stockage.js";

const REPOS_MS = 600_000;
let ferme = 0;

/** La valeur d'autrefois, null si elle n'y est pas ; StockageFerme tant que Vercel n'a pas rouvert l'espace. */
export async function lireAncien(cle) {
  const jeton = process.env.BLOB_READ_WRITE_TOKEN;
  if (!jeton) return null;
  if (Date.now() < ferme) throw new StockageFerme("ancien espace encore fermé");
  const adresse = `https://${jeton.split("_")[3]}.private.blob.vercel-storage.com/${cle.split("/").map(encodeURIComponent).join("/")}.json?cache=0`;
  let r;
  try {
    r = await fetch(adresse, { headers: { authorization: `Bearer ${jeton}` }, cache: "no-store", signal: AbortSignal.timeout(5_000) });
  } catch {
    throw new StockageFerme("ancien espace injoignable");
  }
  if (r.status === 404) return null;
  if (!r.ok) {
    ferme = Date.now() + REPOS_MS;
    throw new StockageFerme(`ancien espace fermé (${r.status})`);
  }
  return (await r.json()).n ?? null;
}

/** Pour les essais. */
export const rouvrirAncien = () => { ferme = 0; };
