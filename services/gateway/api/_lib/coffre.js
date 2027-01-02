// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Les demandes des clients et l'état de leurs postes sont chiffrés avant d'être rangés (AES-256-GCM, clé tirée de
// PASSERELLE_SECRET) : qui lirait la base n'y trouverait ni nom, ni adresse, ni message (ADR-0135).
import { createHash } from "node:crypto";
import { chiffrer, dechiffrer } from "./config.js";

const PRIVE = /^(?:demandes|postes)\//;
// Une fiche effacée ne revient pas d'une copie de sécurité (ADR-0149). On ne garde que son empreinte, le temps qu'une copie
// puisse la contenir.
const RETENUE_S = 3 * 365 * 86400;
const trace = (cle) => `effacees/${createHash("sha256").update(cle).digest("hex").slice(0, 32)}`;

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
    effacer: async (cle) => {
      if (PRIVE.test(cle)) await store.ecrire(trace(cle), 1, { fin: Math.floor(Date.now() / 1000) + RETENUE_S });
      return store.effacer(cle);
    },
    efface: async (cle) => Boolean(await store.lire(trace(cle), { sur: true })),
  };
}
