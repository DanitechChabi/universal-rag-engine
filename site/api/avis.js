// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// « Cette page est-elle claire ? » (ADR-0124) : un oui, un « pas tout à fait », et une phrase si la personne le veut.
// Ni nom, ni adresse, ni témoin de connexion : on garde la page, la réponse, la phrase et le jour. Une empreinte de la
// connexion, effacée sous deux jours, évite seulement les envois en série.
import { enPanne, refus, tableur } from "./_export.js";
import { ajouter, ecrire, lire, lister } from "./_rangement.js";
import { json } from "./_prospects.js";

const PAGE = /^\/(?:[a-z-]{2,30}\/){0,3}$/;
const ID = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;
const PAR_CONNEXION = 12, PAR_JOUR = 400, GARDE_JOURS = 365;

async function empreinte(texte) {
  const h = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(texte));
  return [...new Uint8Array(h)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

/** La réponse vérifiée, ou null. */
export function verifier(b) {
  if (!b || typeof b !== "object" || b.site) return null; // champ piège rempli par les robots
  if (!(Number(b.depuis_ms) >= 1500) || typeof b.clair !== "boolean") return null;
  if (typeof b.page !== "string" || !PAGE.test(b.page)) return null;
  if (b.suite !== undefined && !(typeof b.suite === "string" && ID.test(b.suite))) return null;
  if (b.texte !== undefined && typeof b.texte !== "string") return null;
  const texte = (b.texte || "").replace(/[\u0000-\u001f\u007f]/g, " ").replace(/\s+/g, " ").trim().slice(0, 500);
  return { page: b.page, clair: b.clair, texte, suite: b.suite };
}

export async function POST(request) {
  if (Number(request.headers.get("content-length") || 0) > 4000) return json({ message: "Message trop long." }, 413);
  const v = verifier(await request.json().catch(() => null));
  if (!v) return json({ message: "Requête invalide." }, 400);
  const maintenant = new Date(), jour = maintenant.toISOString().slice(0, 10);
  const ip = (request.headers.get("x-forwarded-for") || "").split(",")[0].trim() || "inconnue";
  const dans = (jours) => maintenant.getTime() + jours * 86400e3;
  try {
    const [deLaConnexion, duJour] = await Promise.all([
      ajouter(`avis/ip/${jour}/${await empreinte(`avis|${jour}|${ip}`)}`, dans(2)),
      ajouter(`avis/jour/${jour}`, dans(2)),
    ]);
    if (deLaConnexion > PAR_CONNEXION || duJour > PAR_JOUR) return json({ message: "Beaucoup de réponses aujourd’hui. Écrivez-nous si vous voulez en dire plus." }, 429);
    // « Pas tout à fait » est gardé dès le clic ; la phrase, si elle vient, complète la même fiche.
    const avant = v.suite && (await lire(`avis/fiches/${v.suite}`));
    const complete = avant && !avant.texte && avant.page === v.page && maintenant - new Date(avant.date) < 3600e3;
    const id = complete ? v.suite : crypto.randomUUID();
    await ecrire(`avis/fiches/${id}`, { id, date: complete ? avant.date : maintenant.toISOString(), page: v.page, clair: v.clair, texte: v.texte }, { fin: dans(GARDE_JOURS) });
    return json({ id }, 201);
  } catch (e) {
    console.error("avis, stockage :", e.message);
    return json({ message: "L’envoi n’a pas marché. Réessayez plus tard ou écrivez-nous." }, 503);
  }
}

/** Export pour le porteur du projet. */
export async function GET(request) {
  const non = refus(request);
  if (non) return non;
  try {
    const lignes = (await lister("avis/fiches/")).map(({ valeur: f }) => ({ ...f, clair: f.clair ? "oui" : "pas tout à fait" }));
    return tableur(`avis-ragoria-${new Date().toISOString().slice(0, 10)}`, ["date", "page", "clair", "texte", "id"], lignes);
  } catch (e) {
    console.error("avis, stockage :", e.message);
    return enPanne();
  }
}
