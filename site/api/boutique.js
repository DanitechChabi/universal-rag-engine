// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Tarif de la boutique (ADR-0079) : lu par la page /acheter et par l'application.
import { DEVISE, DUREES, MAX_UTILISATEURS, reglagesBoutique } from "./_boutique.js";
import { json } from "./_prospects.js";

export function GET() {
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
