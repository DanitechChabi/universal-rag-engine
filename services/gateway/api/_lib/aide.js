// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Le service client (ADR-0135 et 0136) : l'assistant du site, les demandes, l'état des postes. Deux appelants : le site, reconnu
// à l'identité signée par Vercel, et les applications installées, reconnues à leur jeton (essai ou licence, même terminés :
// un client dont la licence est finie a toujours le droit d'être aidé).
import { prevenir } from "./alertes.js";
import { coffre } from "./coffre.js";
import { creer, Refus, suivre } from "./demandes.js";
import { duSite as identiteDuSite } from "./identite.js";
import { verifierJeton } from "./jetons.js";
import { completer, empreinte, reglages } from "./passerelle.js";
import { idPoste, recevoir, repondrePoste } from "./postes.js";

const json = (corps, statut = 200) => new Response(JSON.stringify(corps), { status: statut, headers: { "content-type": "application/json; charset=utf-8", "cache-control": "no-store" } });
const CORPS_MAX = 60_000;

/** Lit la demande, appelle `faire`, et dit les refus en mots simples. */
async function avec(request, faire) {
  if (Number(request.headers.get("content-length") || 0) > CORPS_MAX) return json({ message: "Message trop long." }, 413);
  let b;
  try { b = await request.json(); } catch { b = null; }
  if (!b || typeof b !== "object") return json({ message: "Requête invalide." }, 400);
  try {
    return json(await faire(b));
  } catch (e) {
    if (e instanceof Refus && e.statut !== 503) return json({ message: e.message, champ: e.champ }, e.statut);
    console.error("aide :", e.message);
    return json({ message: "Le service ne répond pas. Réessayez dans un instant." }, 503);
  }
}

const INSTALLATION = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
/** L'application qui appelle : { sujet, type, licence?, poste }, ou null. Le poste est l'installation : le même avant et
 *  après l'achat, et un par ordinateur même quand plusieurs partagent la même licence (ADR-0140). */
function application(request, c) {
  const r = reglages(c.env);
  const qui = verifierJeton((request.headers.get("authorization") || "").replace(/^Bearer\s+/i, ""), { secret: r.secret, clePubliqueEditeur: r.clePubliqueEditeur, cleBoutique: r.cleBoutique, maintenant: c.maintenant, memeFinie: true });
  if (qui.erreur) return null;
  const installation = (request.headers.get("x-ragoria-installation") || "").toLowerCase();
  return { ...qui, poste: idPoste(qui.type === "licence" && INSTALLATION.test(installation) ? `essai:${installation}` : qui.sujet) };
}

export const ACTIONS = {
  /** L'assistant du site : le site a cherché dans ses pages et préparé la demande, la passerelle la fait rédiger. */
  async question(request, c) {
    if (!(await c.duSite(request, c))) return json({ message: "Réservé au site." }, 401);
    const r = reglages(c.env), jour = Math.floor(c.maintenant / 86400);
    const n = await c.store.ajouter(`aide-connexion/${jour}/${empreinte(r.secret, request.headers.get("x-ragoria-visiteur") || "?")}`, { fin: (jour + 2) * 86400 });
    if (n > r.siteParVisiteur) return json({ message: "Assez de questions pour aujourd'hui depuis cette connexion." }, 429);
    return completer(request, { ...c, qui: { type: "site", sujet: "site" } });
  },

  async demande(request, c) {
    const site = (await c.duSite(request, c)) === "production", app = site ? null : application(request, c);
    if (!site && !app) return json({ message: "Réservé au site et aux applications Ragoria." }, 401);
    return avec(request, async (b) => {
      const visiteur = site ? request.headers.get("x-ragoria-visiteur") : empreinte(c.env.PASSERELLE_SECRET, app.sujet);
      const d = await creer({ ...b, origine: site ? "site" : "application", poste: app ? app.poste : "" }, { ...c, visiteur });
      await prevenir(c.env, c.store, c);
      return d;
    });
  },

  async suivre(request, c) {
    if ((await c.duSite(request, c)) !== "production" && !application(request, c)) return json({ message: "Réservé au site et aux applications Ragoria." }, 401);
    return avec(request, async (b) => {
      const { vue, prevenir: alerter } = await suivre(b, c);
      if (alerter) await prevenir(c.env, c.store, c);
      return vue;
    });
  },

  async poste(request, c) {
    const app = application(request, c);
    if (!app) return json({ message: "Réservé aux applications Ragoria." }, 401);
    return avec(request, async (b) => {
      if (b.geste) return repondrePoste(b, { ...c, id: app.poste });
      const { vue, panne } = await recevoir(b, { ...c, id: app.poste, type: app.type, licence: app.licence });
      // Une alerte par poste et par jour, dix en tout : une panne générale ne fait pas sonner le téléphone cent fois.
      const unJour = { fin: c.maintenant + 86400 };
      if (panne && (await c.store.ajouter(`alertes/poste/${app.poste}`, unJour)) === 1 && (await c.store.ajouter(`alertes/postes/${Math.floor(c.maintenant / 86400)}`, unJour)) <= 10) await prevenir(c.env, c.store, c, "poste");
      return vue;
    });
  },
};

/** POST /v1/aide/<action> */
export function aider(request, c) {
  const action = new URL(request.url, "https://x").pathname.split("/").filter(Boolean).pop() || "";
  if (request.method !== "POST" || !Object.hasOwn(ACTIONS, action)) return json({ message: "Action inconnue." }, 404);
  return ACTIONS[action](request, { duSite: identiteDuSite, ...c, ...(action === "question" ? {} : { store: coffre(c.store, c.env) }) });
}
