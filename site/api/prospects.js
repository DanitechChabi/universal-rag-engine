// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Export CSV des personnes qui ont téléchargé Ragoria ou demandé la démonstration (accès : _export.js).
import { reprendreProspects } from "./_ancien.js";
import { enPanne, refus, tableur } from "./_export.js";
import { lister } from "./_rangement.js";

const COLONNES = ["date", "nom", "email", "organisation", "profil", "pays", "usage", "nouvelles", "version",
  "pays_detecte", "ville_detectee", "navigateur", "demande", "compte", "acces_a_ouvrir", "id"];

export async function GET(request) {
  const non = refus(request);
  if (non) return non;
  // Fiches d'avant le 22 décembre 2026 : recopiées dès que Vercel rouvre l'ancien espace ; d'ici là, le
  // nom du fichier dit qu'elles manquent.
  const reprises = await reprendreProspects().catch((e) => (console.error("prospects, reprise :", e.message), null));
  let lignes;
  try {
    lignes = (await lister("prospects/")).map((f) => f.valeur);
  } catch (e) {
    console.error("prospects, stockage :", e.message);
    return enPanne();
  }
  return tableur(`prospects-ragoria-${new Date().toISOString().slice(0, 10)}${reprises === null ? "-sans-les-fiches-anciennes" : ""}`, COLONNES, lignes);
}
