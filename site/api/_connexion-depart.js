// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Départ vers le fournisseur (ADR-0096). Un serveur inconnu est montré à la personne avant de partir : un
// lien piégé ne peut pas envoyer ses courriels vers le Ragoria de quelqu'un d'autre sans qu'elle le voie.
import { application, connu, cookieHotes, hotesConfirmes, lireDemande, ORIGINE, page, pageAccord, pageConfirmation, pageExpiree, SERVICES, versAdresse } from "./_connexion.js";

const indisponible = () =>
  page("Bientôt disponible", "<h1>Cette connexion n’est pas encore ouverte</h1><p>Revenez dans Ragoria : les autres services restent disponibles.</p>", 503);

async function erreur(e) {
  console.error("connexion/depart :", e.message);
  return page("Indisponible", "<h1>La connexion est momentanément indisponible</h1><p>Réessayez dans quelques minutes. Rien n’a été partagé.</p>", 503);
}

export async function GET(request) {
  try {
    const d = lireDemande(new URL(request.url).searchParams);
    if (!d) return pageExpiree();
    if (!application(SERVICES[d.service].fournisseur)) return indisponible();
    if (!connu(d, await hotesConfirmes(request))) return pageConfirmation(d);
    return versAdresse(await pageAccord(d));
  } catch (e) {
    return erreur(e);
  }
}

export async function POST(request) {
  try {
    // La confirmation ne compte que si elle vient de notre propre page.
    const origine = request.headers.get("origin");
    if (origine !== ORIGINE && origine !== `https://${request.headers.get("host")}`) return pageExpiree();
    const d = lireDemande(new URLSearchParams(await request.text()));
    if (!d) return pageExpiree();
    if (!application(SERVICES[d.service].fournisseur)) return indisponible();
    const hotes = [...(await hotesConfirmes(request)).filter((h) => h !== d.hote), d.hote];
    return versAdresse(await pageAccord(d), { "set-cookie": await cookieHotes(hotes) });
  } catch (e) {
    return erreur(e);
  }
}
