// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Suivi d'une commande (ADR-0079) : l'acheteur ou l'application présente le jeton ; la boutique va
// vérifier le paiement chez SasPay et rend la licence signée dès qu'il est confirmé.
import { confirmer, jetonValide, lireCommande, reglagesBoutique, vueCommande } from "./_boutique.js";
import { json } from "./_prospects.js";

export async function POST(request) {
  let b;
  try {
    b = await request.json();
  } catch {
    return json({ erreur: "Requête illisible." }, 400);
  }
  const c = await lireCommande(String(b?.commande ?? ""));
  if (!jetonValide(c, b?.jeton)) return json({ erreur: "Commande introuvable." }, 404);
  try {
    return json(vueCommande(await confirmer(c, reglagesBoutique())));
  } catch (e) {
    console.error(`commande ${c.id} : ${e.message}`);
    return json({ ...vueCommande(c), verification: "indisponible" });
  }
}
