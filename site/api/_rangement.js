// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Ce que le site garde (ADR-0102) : fiches des visiteurs, commandes, clés tirées par le site lui-même. Lève StockageFerme
// si le stockage ne répond pas ; à l'appelant de dire quoi au visiteur.
import { StockageFerme, traiter } from "./_stockage.js";

export { StockageFerme };

/** La fiche, ou null si elle n'existe pas. */
export const lire = async (cle) => (await traiter({ op: "lire", cle })).valeur;

/** « neuf » : false si une fiche de ce nom existe déjà, et elle ne change pas. « fin » (Date) : effacée ensuite. */
export const ecrire = async (cle, valeur, { neuf, fin } = {}) =>
  (await traiter({ op: "ecrire", cle, valeur, neuf, fin: fin && Math.floor(fin / 1000) })).ecrit;

/** Un de plus à ce compteur, compté juste même si deux demandes arrivent ensemble. */
export const ajouter = async (cle, fin) => (await traiter({ op: "ajouter", cle, fin: Math.floor(fin / 1000) })).valeur;

/** Toutes les fiches sous un préfixe, dans l'ordre : [{ cle, valeur }]. */
export async function lister(prefixe) {
  const tout = [];
  for (let apres; ;) {
    const { fiches, suite } = await traiter({ op: "lister", prefixe, apres });
    tout.push(...fiches);
    if (!suite) return tout;
    apres = suite;
  }
}

/** Valeur tirée une seule fois (une clé de signature), la même pour tous même si deux demandes la créent ensemble. */
export async function uneFois(cle, fabriquer) {
  const deja = await lire(cle);
  if (deja) return deja;
  const neuve = { ...fabriquer(), date: new Date().toISOString() };
  return (await ecrire(cle, neuve, { neuf: true })) ? neuve : lire(cle);
}
