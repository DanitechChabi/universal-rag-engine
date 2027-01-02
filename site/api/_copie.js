// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// La part du site dans la copie de sécurité (ADR-0149) : visiteurs, commandes, et les clés que le site a tirées lui-même. La
// clé qui signe les licences n'existe qu'ici : sans elle, plus aucune licence ne pourrait être vendue sans une nouvelle version
// de l'application. Rien ne sort d'ici sans être scellé, et seule la passerelle peut le demander.
import { finCommande } from "./_boutique.js";
import { finVisiteur } from "./_prospects.js";
import { ecrire, lire, lister } from "./_rangement.js";
import { ouvrir, sceller } from "./_sceau.js";

const CLES = ["boutique/cle-licence", "demo/cle-site"];
// Chaque sorte de fiche, et le moment où elle s'efface d'elle-même. Les compteurs et les avis, sans nom et d'un an au plus, n'y
// sont pas.
const SORTES = {
  "prospects/": (v) => finVisiteur(v.date).fin,
  "telechargements/": (v) => finVisiteur(v.date).fin,
  "boutique/commandes/": finCommande,
};

const toutes = async (prefixe) => (await lister(prefixe)).map(({ cle, valeur }) => ({ cle, valeur }));
const recentes = (fiches, depuis) => fiches.filter(({ valeur: v }) => !(depuis && Date.parse(v.date ?? v.cree) <= depuis)).length;

/** Ce qui n'est dans aucune copie, c'est-à-dire ce qui serait perdu aujourd'hui. */
export async function inventaire({ depuis }) {
  const avant = Date.parse(depuis ?? "") || 0;
  const [visiteurs, commandes, cle] = await Promise.all([toutes("prospects/"), toutes("boutique/commandes/"), lire(CLES[0])]);
  return { visiteurs: recentes(visiteurs, avant), commandes: recentes(commandes, avant), cle: Boolean(cle) && !(avant && Date.parse(cle.date) <= avant) };
}

export async function copier({ phrase }) {
  const [cles, ...sortes] = await Promise.all([
    Promise.all(CLES.map(async (cle) => ({ cle, valeur: await lire(cle) }))), ...Object.keys(SORTES).map(toutes),
  ]);
  const fiches = [...cles.filter((f) => f.valeur), ...sortes.flat()];
  return { fiches: fiches.length, partie: await sceller({ fiches }, phrase) };
}

/** Remet ce qui manque, sans toucher à ce qui existe. Une fiche dont la durée est passée ne revient pas. */
export async function remettre({ partie, phrase }) {
  const contenu = await ouvrir(partie, phrase);
  if (!contenu) return null;
  let remises = 0;
  for (const { cle, valeur } of contenu.fiches) {
    const sorte = Object.keys(SORTES).find((p) => cle.startsWith(p)), fin = sorte && SORTES[sorte](valeur);
    if (sorte && fin > Date.now() && (await ecrire(cle, valeur, { neuf: true, fin }))) remises += 1;
    // Une clé perdue a été remplacée par une neuve, que les applications déjà installées ne connaissent pas : l'ancienne revient.
    if (CLES.includes(cle) && (await lire(cle))?.publique !== valeur.publique) { await ecrire(cle, valeur); remises += 1; }
  }
  return { remises };
}
