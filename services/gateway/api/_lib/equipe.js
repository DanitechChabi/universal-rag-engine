// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Ce que l'équipe d'Archivexa voit et fait depuis /equipe (ADR-0135 et 0136). Même connexion que /admin.
import { garde, json } from "./admin.js";
import { abonner, adresseValide, appareils, clePublique, prevenir } from "./alertes.js";
import { coffre } from "./coffre.js";
import { lister, Refus, toutes, traiterDemande } from "./demandes.js";
import { listerPostes, traiterPoste } from "./postes.js";

/** GET : la liste. POST : une fiche, ou un geste. */
const page = (liste, geste) => async (request, { env, store: magasin, maintenant, fetchFn }) => {
  const store = coffre(magasin, env);
  const poste = request.method === "POST", non = garde(request, env, maintenant, poste);
  if (non) return non;
  try {
    if (!poste) return json(await liste(store, maintenant));
    const b = await request.json().catch(() => null);
    if (!b || typeof b !== "object") return json({ message: "Requête invalide." }, 400);
    return json(await geste(store, b, maintenant, { env, fetchFn }));
  } catch (e) {
    if (e instanceof Refus && e.statut !== 503) return json({ message: e.message }, e.statut);
    console.error("équipe :", e.message);
    return json({ message: "Le stockage ne répond pas. Réessayez dans un instant." }, 503);
  }
};

export const demandes = page(lister, traiterDemande);

/** Un poste, avec les demandes qui en viennent et les autres postes du même client. */
export const postes = page(listerPostes, async (store, b, maintenant) => {
  const r = await traiterPoste(store, b, maintenant);
  if (!r.poste || b.geste) return r;
  const { id, etat } = r.poste, client = etat.client.toLowerCase(), [d, l] = await Promise.all([toutes(store), client ? listerPostes(store, maintenant) : { postes: [] }]);
  return { ...r, demandes: d.filter((x) => x.poste === id).map(({ numero, sujet, etat: e, cree }) => ({ numero, sujet, etat: e, cree })),
           autres: l.postes.filter((x) => x.id !== id && x.client.toLowerCase() === client) };
});

/** Les téléphones prévenus d'une nouvelle demande. */
export async function alertes(request, c) {
  const { env, store, maintenant } = c, non = garde(request, env, maintenant, request.method === "POST");
  if (non) return non;
  try {
    if (request.method === "GET") return json({ cle: await clePublique(env, store), appareils: await appareils(store) });
    const b = await request.json().catch(() => null);
    if (b?.geste === "essayer") return json({ prevenus: await prevenir(env, store, c) });
    if (b?.geste === "retirer" && /^[0-9a-f]{16}$/.test(b.id)) return json({ appareils: await abonner(store, { retirer: b.id }, maintenant) });
    if (!adresseValide(b?.adresse)) return json({ message: "Ce navigateur n'est pas reconnu." }, 400);
    return json({ appareils: await abonner(store, { adresse: b.adresse, appareil: b.appareil, cles: b.cles }, maintenant) });
  } catch (e) {
    console.error("équipe, alertes :", e.message);
    return json({ message: "Le stockage ne répond pas. Réessayez dans un instant." }, 503);
  }
}
