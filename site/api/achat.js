// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Achat d'une licence (ADR-0079) : la boutique calcule le prix, crée la page de paiement SasPay et
// garde la commande. Le jeton remis à l'acheteur (ou à l'application) sert à suivre la commande ;
// seule son empreinte est conservée.
import crypto from "node:crypto";
import { accord, DEVISE, devis, ecrireCommande, empreinte, nouvelleCommande, periode, reglagesBoutique, validerAchat } from "./_boutique.js";
import { json } from "./_prospects.js";
import { creerSession } from "./_saspay.js";

export async function POST(request) {
  const reglages = reglagesBoutique();
  if (!reglages.ouvert) return json({ erreur: "La boutique n’est pas encore ouverte." }, 503);
  let corps;
  try {
    corps = await request.json();
  } catch {
    return json({ erreur: "Requête illisible." }, 400);
  }
  const { valeur, erreurs } = validerAchat(corps);
  if (erreurs) return json({ erreur: "Vérifiez le formulaire.", champs: erreurs }, 422);

  const id = nouvelleCommande();
  const jeton = crypto.randomBytes(24).toString("base64url");
  const montant = devis(reglages.prix, valeur.utilisateurs, valeur.mois);
  const { debut, fin } = periode(valeur.mois, valeur.debut);
  const retour = valeur.retour ?? `${new URL(request.url).origin}/acheter/?commande=${id}`;
  let session;
  try {
    session = await creerSession(reglages.saspay, {
      montant,
      devise: DEVISE,
      email: valeur.email,
      nom: valeur.nom,
      description: `Ragoria, ${valeur.organisation}, ${valeur.utilisateurs} utilisateur(s), ${valeur.mois} mois`,
      retour,
      metadata: { commande: id },
    });
  } catch (e) {
    console.error(`achat ${id} : ${e.message}`);
    return json({ erreur: "Le service de paiement ne répond pas. Réessayez dans un instant." }, 502);
  }
  if (!session?.id || !session?.checkout_url) {
    console.error(`achat ${id} : réponse SasPay sans session`);
    return json({ erreur: "Le service de paiement ne répond pas. Réessayez dans un instant." }, 502);
  }
  await ecrireCommande({
    id,
    jeton_sha256: empreinte(jeton),
    statut: "en_attente",
    origine: valeur.origine,
    organisation: valeur.organisation,
    nom: valeur.nom,
    email: valeur.email,
    utilisateurs: valeur.utilisateurs,
    mois: valeur.mois,
    debut_demande: valeur.debut,
    prix: reglages.prix,
    montant,
    devise: DEVISE,
    session_id: session.id,
    checkout_url: session.checkout_url,
    cree: new Date().toISOString(),
    ...accord(valeur),
  });
  return json({ commande: id, jeton, checkout_url: session.checkout_url, montant, devise: DEVISE, debut, fin }, 201);
}
