// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Qui vend et qui répond (ADR-0137) : une seule source pour les mentions légales, les conditions, les reçus et la boutique.
// Registre du commerce et du crédit mobilier du 16 septembre 2026, attestation d'IFU.
export const EDITEUR = {
  nom: "Archivexa",
  exploitant: "Daniel Joseph Junior CHABI BOUKO",
  rccm: "RB/ABC/26 A 146247",
  ifu: "0202641955226",
  courriel: "read.archicorp@gmail.com",
  ville: { fr: "Abomey-Calavi, Bénin", en: "Abomey-Calavi, Benin" },
  // L'adresse complète et le téléphone sont exigés avant toute vente en ligne (Code du numérique, art. 328 et 338). Ce sont aussi
  // ceux d'une personne : publiés seulement après son accord. D'ici là, la boutique ne peut pas ouvrir.
  adresse: null,
  telephone: null,
};

/** Tout ce que la loi demande d'afficher avant de vendre est-il rempli ? */
export const peutVendre = (e = EDITEUR) => [e.nom, e.exploitant, e.rccm, e.ifu, e.courriel, e.adresse, e.telephone].every(Boolean);

/** Version des conditions de vente acceptées à l'achat : gardée avec la commande. À changer avec le texte. */
export const VERSION_VENTE = "2027-01-02";
