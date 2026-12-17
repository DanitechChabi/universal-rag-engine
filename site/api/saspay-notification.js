// Notification SasPay (ADR-0079). Son contenu n'est jamais cru : une notification authentique et
// récente déclenche seulement la vérification des commandes en attente auprès de SasPay.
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
  if (!ok) return json({ erreur: "signature refusée" }, 401);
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
