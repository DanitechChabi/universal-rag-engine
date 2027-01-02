// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// La copie de sécurité d'Archivexa (ADR-0149) : ce que le stockage en ligne contient d'irremplaçable, dans un seul fichier que la
// personne range où elle veut, fermé par une phrase qu'elle est seule à connaître. Supabase ne sauvegarde pas un projet
// gratuit. La part du site (visiteurs, commandes, clé des licences) arrive déjà scellée ; la passerelle ne la lit pas.
import { garde, json } from "./admin.js";
import { prevenir } from "./alertes.js";
import { coffre } from "./coffre.js";
import { finDemande } from "./demandes.js";
import { finPoste } from "./postes.js";
import { marque, normale, ouvrir, sceller } from "./sceau.js";
import { identite } from "./stockage.js";

const SITE = process.env.RAGORIA_SITE_URL || "https://ragoria.vercel.app";
const DERNIERE = "copies/derniere";
const SORTES = { "demandes/": finDemande, "postes/": finPoste };
const LETTRES_MIN = 20, RAPPEL_S = 30 * 86400;

class Refus extends Error { constructor(statut, message, plus) { super(message); Object.assign(this, { statut, plus }); } }

async function duSite(corps, fetchFn) {
  const r = await fetchFn(`${SITE}/api/prospects`, {
    method: "POST", headers: { authorization: `Bearer ${identite()}`, "content-type": "application/json" },
    body: JSON.stringify(corps), signal: AbortSignal.timeout(20_000),
  });
  const rep = await r.json().catch(() => ({}));
  if (r.status === 422) throw new Refus(422, rep.message);
  if (!r.ok) throw new Error(`site : ${r.status}`);
  return rep;
}

const toutes = async (store) => (await Promise.all(Object.keys(SORTES).map((p) => store.lister(p)))).flat();

/** La dernière copie, et ce qui n'y est pas encore. */
async function etatCopie(store, fetchFn) {
  const d = await store.lire(DERNIERE, { sur: true }), avant = d ? Date.parse(d.date) : 0;
  const [site, demandes] = await Promise.all([duSite({ geste: "inventaire", depuis: d?.date }, fetchFn), store.lister("demandes/")]);
  return {
    derniere: d && { date: d.date, fiches: d.fiches },
    attente: { ...site, demandes: demandes.filter(({ valeur: f }) => Date.parse(f.echanges?.at(-1)?.le ?? f.cree) > avant).length },
  };
}

async function copier(store, { phrase, nouvelle }, { fetchFn, maintenant }) {
  if (normale(phrase).replaceAll(" ", "").length < LETTRES_MIN) throw new Refus(422, `Votre phrase est trop courte : ${LETTRES_MIN} lettres au moins.`);
  const d = await store.lire(DERNIERE, { sur: true });
  // Une phrase mal tapée fermerait la copie pour toujours : elle est comparée à celle de la dernière fois.
  if (d && !nouvelle && (await marque(phrase, d.sel)).marque !== d.marque) throw new Refus(409, "Ce n’est pas la phrase de votre dernière copie.", { autre: true });
  const [site, fiches] = await Promise.all([duSite({ geste: "copier", phrase }, fetchFn), toutes(store)]);
  const date = new Date(maintenant * 1000).toISOString(), total = site.fiches + fiches.length;
  const copie = { ragoria: "copie de sécurité", version: 1, date, parties: { site: site.partie, passerelle: await sceller({ fiches }, phrase) } };
  await store.ecrire(DERNIERE, { date, fiches: total, ...(await marque(phrase)) });
  return { nom: `Ragoria copie ${date.slice(0, 10)}.txt`, copie, fiches: total };
}

/** Remet ce qui manque. Ce qui existe ne change pas ; ce qui a été effacé à la demande d'une personne ne revient pas. */
async function remettre(store, { phrase, copie }, { fetchFn, maintenant }) {
  const contenu = await ouvrir(copie?.parties?.passerelle ?? {}, phrase);
  if (!contenu) throw new Refus(422, "Cette phrase n’ouvre pas la copie.");
  let remises = 0;
  for (const { cle, valeur } of contenu.fiches) {
    const sorte = Object.keys(SORTES).find((p) => cle.startsWith(p)), fin = sorte && SORTES[sorte](valeur);
    if (!sorte || fin <= maintenant || (await store.lire(cle, { sur: true })) || (await store.efface(cle))) continue;
    if (await store.ecrire(cle, valeur, { fin })) remises += 1;
  }
  return { remises: remises + (await duSite({ geste: "remettre", partie: copie.parties.site, phrase }, fetchFn)).remises, date: copie.date };
}

/** GET /api/admin/copie : où en est-on. POST { geste: "copier" | "remettre", phrase, … }. */
export async function copie(request, c) {
  const { env, maintenant, fetchFn } = c, poste = request.method === "POST", non = garde(request, env, maintenant, poste);
  if (non) return non;
  const store = coffre(c.store, env);
  try {
    if (!poste) return json(await etatCopie(store, fetchFn));
    const b = await request.json().catch(() => null), faire = { copier, remettre }[b?.geste];
    return faire ? json(await faire(store, b, c)) : json({ message: "Requête invalide." }, 400);
  } catch (e) {
    if (e instanceof Refus) return json({ message: e.message, ...e.plus }, e.statut);
    console.error("copie :", e.message);
    return json({ message: "Le stockage ou le site ne répond pas. Réessayez dans un instant." }, 503);
  }
}

/** Trente jours sans copie : le téléphone de l'équipe le dit, en journée, une fois par mois au plus. */
export async function rappelerCopie(env, magasin, c) {
  try {
    const heure = new Date(c.maintenant * 1000).getUTCHours();
    if (heure < 8 || heure > 18) return 0;
    const d = await magasin.lire(DERNIERE, { sur: true });
    if (d && c.maintenant - Date.parse(d.date) / 1000 < RAPPEL_S) return 0;
    if ((await magasin.ajouter("alertes/copie", { fin: c.maintenant + RAPPEL_S })) > 1) return 0;
    return await prevenir(env, magasin, c, "copie");
  } catch (e) {
    console.error("rappel de copie :", e.message);
    return 0;
  }
}
