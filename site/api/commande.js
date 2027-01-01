// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Suivi d'une commande (ADR-0079, 0137) : l'acheteur ou l'application présente le jeton ; la boutique va vérifier le paiement
// chez SasPay et rend la licence signée, avec de quoi dresser le reçu. Lien perdu : numéro de commande et courriel de l'achat.
import { confirmer, empreinte, jetonValide, lireCommande, reglagesBoutique, retrouver, vueCommande } from "./_boutique.js";
import { json } from "./_prospects.js";
import { ajouter } from "./_rangement.js";

const ESSAIS_PAR_JOUR = 15;

async function lienPerdu(b, request) {
  const jour = new Date().toISOString().slice(0, 10), ip = (request.headers.get("x-forwarded-for") || "").split(",")[0].trim();
  if ((await ajouter(`boutique/retrouver/${jour}/${empreinte(`${jour}|${ip}`).slice(0, 24)}`, Date.now() + 2 * 86400e3)) > ESSAIS_PAR_JOUR)
    return json({ erreur: "Trop d’essais aujourd’hui. Écrivez-nous depuis la page Assistance." }, 429);
  const r = await retrouver(b.commande, b.email);
  return r ? json({ commande: r.commande.id, jeton: r.jeton }) : json({ erreur: "Aucune commande ne correspond à ce numéro et à ce courriel." }, 404);
}

export async function POST(request) {
  let b;
  try {
    b = await request.json();
  } catch {
    return json({ erreur: "Requête illisible." }, 400);
  }
  try {
    if (b?.email !== undefined && !b?.jeton) return await lienPerdu(b, request);
  } catch (e) {
    console.error(`commande, lien perdu : ${e.message}`);
    return json({ erreur: "Le service ne répond pas. Réessayez dans un instant." }, 503);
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
