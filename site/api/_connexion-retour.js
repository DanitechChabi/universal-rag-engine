// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Retour du fournisseur (ADR-0096) : la personne repart vers son Ragoria avec un billet scellé de trois
// minutes, inutilisable sans le secret gardé par cette installation. Aucun jeton n'est demandé ici.
import { BILLET_S, desceller, pageExpiree, sceller, versAdresse } from "./_connexion.js";

export async function GET(request) {
  try {
    const p = new URL(request.url).searchParams;
    const e = await desceller("etat", p.get("state"));
    if (!e) return pageExpiree();
    const retour = new URL(e.retour);
    retour.searchParams.set("etat", e.etat);
    const code = p.get("code");
    if (p.get("error") || !code || code.length > 4000) {
      // « consent_required » et voisins : l'organisation exige l'accord de son administrateur.
      const detail = `${p.get("error") || ""} ${p.get("error_description") || ""}`;
      retour.searchParams.set("erreur", /AADSTS(65001|90094|90095|900941)|admin_policy|consent_required/.test(detail) ? "administrateur" : "refus");
    } else {
      retour.searchParams.set("billet", await sceller("billet", { service: e.service, code, v: e.v, defi: e.defi }, BILLET_S));
    }
    return versAdresse(retour.href);
  } catch (e) {
    console.error("connexion/retour :", e.message);
    return pageExpiree();
  }
}
