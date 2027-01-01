// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Stockage en ligne d'Archivexa (ADR-0102) : une fonction Supabase, services/stockage. Aucune clé : Vercel signe
// l'identité de la fonction en ligne, le stockage la vérifie et n'ouvre que l'espace de ce projet.
// Ce fichier existe en deux exemplaires identiques (site/api/_stockage.js et services/gateway/api/_lib/stockage.js), car
// Vercel publie chaque dossier séparément ; services/stockage/tests/copies.test.mjs vérifie qu'ils le restent.
const ADRESSE = process.env.RAGORIA_STOCKAGE_URL || "https://mkbjzrrjpgancpdaqjhd.supabase.co/functions/v1/stockage";
const DELAI_MS = 8_000;
const REPOS_MS = 15_000; // après une panne, on ne fait pas attendre chaque visiteur huit secondes
const LOT_MAX = 50;

/** Le stockage ne répond pas (panne, plafond atteint, identité refusée) : on ne sait pas si la fiche existe. */
export class StockageFerme extends Error {}

/** Jeton d'identité de la fonction en cours, posé par Vercel sur la demande (lu comme le fait le kit @vercel/oidc). */
export function identite() {
  const contexte = globalThis[Symbol.for("@vercel/request-context")]?.get?.();
  return contexte?.headers?.["x-vercel-oidc-token"] || process.env.VERCEL_OIDC_TOKEN || "";
}

// PostgreSQL refuse le caractère nul et les demi-caractères : un nom mal collé ne doit pas faire perdre une fiche.
const propre = (_, v) => (typeof v === "string" ? v.replaceAll("\0", "").toWellFormed() : v);

let ferme = 0;

async function envoyer(operations) {
  const jeton = identite();
  if (!jeton) throw new StockageFerme("identité Vercel absente (hors ligne, ou réglage OIDC du projet)");
  if (Date.now() < ferme) throw new StockageFerme("stockage en panne il y a un instant");
  let r;
  try {
    r = await fetch(ADRESSE, {
      method: "POST",
      // Exécuté à Paris, à côté de la base : un seul aller-retour lointain, quelle que soit la région de Vercel.
      headers: { authorization: `Bearer ${jeton}`, "content-type": "application/json", "x-region": "eu-west-3" },
      body: JSON.stringify({ operations }, propre),
      signal: AbortSignal.timeout(DELAI_MS),
    });
    if (r.ok) return (await r.json()).resultats;
  } catch (e) {
    ferme = Date.now() + REPOS_MS;
    throw new StockageFerme(`stockage injoignable (${e.name})`);
  }
  if (r.status >= 500 || r.status === 402) ferme = Date.now() + REPOS_MS;
  throw new StockageFerme(`stockage refusé (${r.status})`);
}

let lot = null;

/** Une opération de rangement.traiter. Celles demandées au même instant partent ensemble, dans l'ordre. */
export async function traiter(operation) {
  if (!lot || lot.operations.length >= LOT_MAX) {
    const nouveau = { operations: [], resultats: null };
    nouveau.resultats = Promise.resolve().then(() => {
      if (lot === nouveau) lot = null;
      return envoyer(nouveau.operations);
    });
    lot = nouveau;
  }
  const { operations, resultats } = lot;
  const rang = operations.push(operation) - 1;
  const rep = (await resultats)[rang];
  if (rep?.plein) throw new StockageFerme("plafond de l'offre gratuite atteint");
  return rep;
}

/** Pour les essais : oublie la dernière panne. */
export const rouvrir = () => { ferme = 0; };
