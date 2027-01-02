// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Ce que la passerelle garde (ADR-0102) : compteurs du jour, pauses des fournisseurs, réglages chiffrés de la page
// /admin, pages partagées chiffrées par Ragoria. Aucun contenu de question ni de réponse n'y est écrit.
import { lireAncien } from "./ancien.js";
import { StockageFerme, traiter } from "./stockage.js";

export { StockageFerme };

const DANS_L_ANCIEN = /^(partages|config)\//;

/** Ce que devient une page partagée après sa date : son contenu est effacé, il ne reste que la raison. */
export const finDePage = (page) => (page?.fin ? { fin: page.fin, ensuite: { arret: "fin" } } : {});

async function reprendre(cle) {
  const valeur = await lireAncien(cle);
  if (valeur !== null) await traiter({ op: "ecrire", cle, valeur, neuf: true, ...(cle.startsWith("partages/") ? finDePage(valeur) : {}) });
  return valeur;
}

export const magasin = {
  /** null si la fiche n'existe pas. « sur » : lève StockageFerme si le stockage ne répond pas, au lieu de null.
   *  Un compteur illisible vaut zéro (les questions continuent) ; une page partagée illisible n'est pas une page absente. */
  async lire(cle, { sur = false } = {}) {
    try {
      const { valeur } = await traiter({ op: "lire", cle });
      return valeur === null && DANS_L_ANCIEN.test(cle) ? await reprendre(cle) : valeur;
    } catch (e) {
      if (sur || !(e instanceof StockageFerme)) throw e;
      return null;
    }
  },

  /** false si le stockage ne l'a pas pris. « fin » (secondes) : la fiche disparaît, ou laisse la place à « ensuite ». */
  async ecrire(cle, valeur, { fin, ensuite } = {}) {
    try {
      await traiter({ op: "ecrire", cle, valeur, fin, ensuite });
      return true;
    } catch (e) {
      if (!(e instanceof StockageFerme)) throw e;
      console.error(`stockage, écriture ${cle.split("/")[0]} : ${e.message}`);
      return false;
    }
  },

  /** Compteur : un de plus, compté juste même si deux demandes arrivent ensemble. */
  async ajouter(cle, { fin }) {
    try {
      return (await traiter({ op: "ajouter", cle, fin })).valeur;
    } catch (e) {
      if (!(e instanceof StockageFerme)) throw e;
      return null;
    }
  },

  /** Toutes les fiches sous un préfixe, dans l'ordre : [{ cle, valeur }]. Lève StockageFerme si le stockage ne répond pas. */
  async lister(prefixe) {
    const tout = [];
    for (let apres; ;) {
      const { fiches, suite } = await traiter({ op: "lister", prefixe, apres });
      tout.push(...fiches);
      if (!suite) return tout;
      apres = suite;
    }
  },

  /** Enlève une fiche, à la demande d'une personne ou de l'équipe. */
  effacer: async (cle) => (await traiter({ op: "effacer", cle })).efface,

  /** Efface ce qui a pris fin ; appelé chaque jour. */
  menage: () => traiter({ op: "menage" }),

  /** Place prise et contenus envoyés dans le mois, avec nos plafonds. */
  etat: () => traiter({ op: "etat" }),
};
