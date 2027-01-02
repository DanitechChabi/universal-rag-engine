// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// GET : export CSV des personnes qui ont téléchargé Ragoria ou demandé la démonstration (accès : _export.js).
// POST : la part du site dans la copie de sécurité (ADR-0149), demandée par la passerelle et par elle seule.
import { reprendreProspects } from "./_ancien.js";
import { copier, inventaire, remettre } from "./_copie.js";
import { enPanne, refus, tableur } from "./_export.js";
import { deLaPasserelle } from "./_identite.js";
import { json } from "./_prospects.js";
import { lister } from "./_rangement.js";

const COLONNES = ["date", "nom", "email", "organisation", "profil", "pays", "usage", "nouvelles", "version",
  "pays_detecte", "ville_detectee", "navigateur", "demande", "compte", "acces_a_ouvrir", "id"];

export async function GET(request) {
  const non = refus(request);
  if (non) return non;
  // Fiches d'avant le 22 décembre 2026 : recopiées dès que Vercel rouvre l'ancien espace ; d'ici là, le
  // nom du fichier dit qu'elles manquent.
  const reprises = await reprendreProspects().catch((e) => (console.error("prospects, reprise :", e.message), null));
  let lignes;
  try {
    lignes = (await lister("prospects/")).map((f) => f.valeur);
  } catch (e) {
    console.error("prospects, stockage :", e.message);
    return enPanne();
  }
  return tableur(`prospects-ragoria-${new Date().toISOString().slice(0, 10)}${reprises === null ? "-sans-les-fiches-anciennes" : ""}`, COLONNES, lignes);
}

const GESTES = { inventaire, copier, remettre };

export async function repondre(request, { reconnaitre = deLaPasserelle, fetchFn = fetch, maintenant = Math.floor(Date.now() / 1000) } = {}) {
  // Une version d'essai de la passerelle n'a pas à voir les vraies fiches.
  if ((await reconnaitre(request, { fetchFn, maintenant })) !== "production") return json({ message: "Introuvable." }, 404);
  const b = await request.json().catch(() => null), faire = b && Object.hasOwn(GESTES, b.geste) ? GESTES[b.geste] : null;
  if (!faire) return json({ message: "Requête invalide." }, 400);
  try {
    const r = await faire(b);
    return r ? json(r) : json({ message: "Cette phrase n’ouvre pas la copie." }, 422);
  } catch (e) {
    console.error(`copie, ${b.geste} : ${e.message}`);
    return json({ message: "Le stockage ne répond pas." }, 503);
  }
}

export const POST = (request) => repondre(request);
