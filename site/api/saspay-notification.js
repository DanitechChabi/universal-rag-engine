// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Notification SasPay (ADR-0079). Son contenu n'est jamais cru : une notification authentique et
// récente déclenche seulement la vérification des commandes en attente auprès de SasPay.
// SasPay vérifie que l'adresse répond avant de l'enregistrer (son secret n'existe pas encore) : un
// appel non signé reçoit donc une réponse 200 polie, mais ne déclenche jamais rien.
import { commandesEnAttente, confirmer, reglagesBoutique } from "./_boutique.js";
import { json } from "./_prospects.js";
import { notificationValide } from "./_saspay.js";

export async function POST(request) {
  const reglages = reglagesBoutique();
  const brut = await request.text();
  const ok = notificationValide(
    brut,
    request.headers.get("x-webhook-timestamp"),
    request.headers.get("x-webhook-signature"),
    reglages.saspay.secret,
  );
  if (!ok) {
    if (request.headers.get("x-webhook-signature")) console.warn("notification SasPay : signature refusée");
    return json({ recu: false, motif: "notification non signée ou signature refusée : aucune action" });
  }
  const evenement = request.headers.get("x-webhook-event") || "";
  if (!evenement.startsWith("transaction.")) return json({ recu: true });
  let verifiees = 0;
  for (const c of await commandesEnAttente()) {
    try {
      await confirmer(c, reglages);
      verifiees++;
    } catch (e) {
      console.error(`notification : commande ${c.id} : ${e.message}`);
    }
  }
  return json({ recu: true, verifiees });
}

// Vérification de disponibilité de l'adresse (tableau de bord SasPay, supervision).
export function GET() {
  return json({ service: "notifications SasPay de la boutique Ragoria", methode: "POST signé" });
}
