// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Les demandes des clients et l'état de leurs postes sont chiffrés avant d'être rangés (AES-256-GCM, clé tirée de
// PASSERELLE_SECRET) : qui lirait la base n'y trouverait ni nom, ni adresse, ni message (ADR-0135).
import { chiffrer, dechiffrer } from "./config.js";

const PRIVE = /^(?:demandes|postes)\//;

/** Le même magasin ; ce qui est privé y entre chiffré et en sort lisible. Les compteurs restent tels quels. */
export function coffre(store, env) {
  const ouvrir = (cle, v) => {
    if (!PRIVE.test(cle) || typeof v !== "string") return v;
    try { return dechiffrer(v, env.PASSERELLE_SECRET); } catch { console.error("coffre : fiche illisible (secret changé ?)"); return null; }
  };
  return {
    lire: async (cle, options) => ouvrir(cle, await store.lire(cle, options)),
    ecrire: (cle, valeur, options) => store.ecrire(cle, PRIVE.test(cle) ? chiffrer(valeur, env.PASSERELLE_SECRET) : valeur, options),
    lister: async (prefixe) => (await store.lister(prefixe)).map(({ cle, valeur }) => ({ cle, valeur: ouvrir(cle, valeur) })).filter((x) => x.valeur),
    ajouter: (cle, options) => store.ajouter(cle, options),
    effacer: (cle) => store.effacer(cle),
  };
}
