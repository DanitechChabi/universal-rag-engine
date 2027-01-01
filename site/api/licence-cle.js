// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Clé publique de la boutique (ADR-0079), à livrer dans le produit (core/src/urag_core/licence_boutique.pub).
import { cleBoutique } from "./_boutique.js";

export async function GET() {
  const { publique } = await cleBoutique();
  return new Response(publique, { headers: { "content-type": "text/plain; charset=utf-8", "cache-control": "no-store" } });
}
