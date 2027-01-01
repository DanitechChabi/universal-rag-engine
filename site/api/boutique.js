// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Tarif de la boutique (ADR-0079) : lu par la page /acheter et par l'application. /api/licence-cle arrive ici aussi
// (vercel.json) : la clé publique de la boutique, à livrer dans le produit (core/src/urag_core/licence_boutique.pub).
import { cleBoutique, DEVISE, DUREES, MAX_UTILISATEURS, reglagesBoutique } from "./_boutique.js";
import { json } from "./_prospects.js";

export async function GET(request) {
  const u = new URL(request?.url || "/", "https://x");
  if (u.searchParams.has("cle") || u.pathname.endsWith("/licence-cle")) {
    const { publique } = await cleBoutique();
    return new Response(publique, { headers: { "content-type": "text/plain; charset=utf-8", "cache-control": "no-store" } });
  }
  const r = reglagesBoutique();
  return json({
    ouvert: r.ouvert,
    prix_utilisateur_mois: r.prix,
    devise: DEVISE,
    durees: DUREES,
    max_utilisateurs: MAX_UTILISATEURS,
    bac_a_sable: r.saspay.bacASable,
  });
}
