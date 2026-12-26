// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Faux stockage en ligne pour les essais : même forme de demande et de réponse que services/stockage (ADR-0102).
import assert from "node:assert/strict";

export const ADRESSE = "https://mkbjzrrjpgancpdaqjhd.supabase.co/functions/v1/stockage";
export const fiches = new Map();
export const fins = new Map();
export const panne = { active: false };

const rep = (corps, status = 200) => new Response(JSON.stringify(corps), { status, headers: { "content-type": "application/json" } });
process.env.VERCEL_OIDC_TOKEN = "jeton-de-vercel";

function une(o) {
  if (o.op === "lire") return { valeur: fiches.get(o.cle) ?? null };
  if (o.op === "ecrire") {
    if (o.neuf && fiches.has(o.cle)) return { ecrit: false };
    fiches.set(o.cle, o.valeur);
    fins.set(o.cle, o.fin);
    return { ecrit: true };
  }
  if (o.op === "ajouter") {
    fiches.set(o.cle, (fiches.get(o.cle) ?? 0) + 1);
    fins.set(o.cle, o.fin);
    return { valeur: fiches.get(o.cle) };
  }
  if (o.op === "lister") {
    // Deux fiches par page : la suite est donc toujours exercée.
    const cles = [...fiches.keys()].filter((k) => k.startsWith(o.prefixe) && (!o.apres || k > o.apres)).sort();
    return { fiches: cles.slice(0, 2).map((cle) => ({ cle, valeur: fiches.get(cle) })), suite: cles.length > 2 ? cles[1] : null };
  }
  throw new Error(`opération inconnue : ${o.op}`);
}

/** Réponse du stockage, ou null si l'adresse n'est pas la sienne. */
export function repondre(url, init) {
  if (String(url) !== ADRESSE) return null;
  assert.equal(init.headers.authorization, "Bearer jeton-de-vercel");
  if (panne.active) return rep({ code: "indisponible" }, 503);
  return rep({ resultats: JSON.parse(init.body).operations.map(une) });
}
