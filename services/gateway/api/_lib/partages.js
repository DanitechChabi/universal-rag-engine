// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Pages partagées par un lien (ADR-0101). Ragoria chiffre la page avant l'envoi (AES-GCM) et la clé reste dans la
// partie du lien que les navigateurs n'envoient jamais (après « # ») : la passerelle garde un texte illisible.
//   POST   /v1/partages            {contenu, jours}  → {id, gestion, fin}        jeton de Ragoria exigé
//   GET    /v1/partages/<id>                         → {contenu, fin}            public, lu par la page de lecture
//   PUT    /v1/partages/<id>       {contenu?, jours?} → {fin}                    jeton et clé de gestion
//   DELETE /v1/partages/<id>                                                     clé de gestion seule : un lien
//                                                    s'arrête même après la fin de l'essai ou de la licence
import { createHmac, randomBytes, timingSafeEqual } from "node:crypto";
import { finDePage, StockageFerme } from "./magasin.js";
import { empreinte, erreurOpenAI, identifier, jour, reglages } from "./passerelle.js";

const ID = /^[A-Za-z0-9_-]{22}$/;
const CONTENU = /^[A-Za-z0-9_-]{40,}$/;
const LECTURE = { "access-control-allow-origin": "*", "x-content-type-options": "nosniff" };

const signer = (secret, usage, valeur) => createHmac("sha256", secret).update(`${usage}|${valeur}`).digest();
const egal = (a, b) => a.length === b.length && timingSafeEqual(a, b);

/** Dix octets au hasard et six de signature : un identifiant inventé est refusé sans lire l'espace de stockage. */
function nouvelId(secret) {
  const hasard = randomBytes(10);
  return Buffer.concat([hasard, signer(secret, "partage", hasard.toString("hex")).subarray(0, 6)]).toString("base64url");
}

export function idValide(secret, id) {
  if (!secret || !ID.test(id)) return false;
  const brut = Buffer.from(id, "base64url");
  return egal(brut.subarray(10), signer(secret, "partage", brut.subarray(0, 10).toString("hex")).subarray(0, 6));
}

/** Écriture suivie : un lien n'est annoncé (ou arrêté) que si l'espace de stockage l'a vraiment pris. À sa date de fin,
 *  le contenu est effacé par le stockage lui-même, que quelqu'un ouvre le lien ou non. */
const garder = async (store, id, page) => (await store.ecrire(cleStockage(id), page, finDePage(page))) !== false;
const PANNE = "L'hébergement des pages partagées ne répond pas pour le moment. Les liens déjà créés restent valables : réessayez plus tard.";
const enPanne = () => erreurOpenAI(503, PANNE, "indisponible");

/** La page gardée, null si elle n'existe pas, FERME si l'espace de stockage ne répond pas. Confondre les deux ferait
 *  dire « lien inconnu » au destinataire, et ferait noter le lien comme arrêté par l'application qui l'a créé. */
const FERME = Symbol("stockage fermé");
const chercher = (store, id) =>
  store.lire(cleStockage(id), { sur: true }).catch((e) => {
    if (e instanceof StockageFerme) return FERME;
    throw e;
  });

const cleGestion = (secret, id) => signer(secret, "partage-gestion", id).toString("base64url");
const cleStockage = (id) => `partages/${id}`;

const json = (corps, statut = 200, entetes = {}) =>
  new Response(JSON.stringify(corps), {
    status: statut,
    headers: { "content-type": "application/json; charset=utf-8", "cache-control": "no-store", ...entetes },
  });

const refusLecture = (statut, code, message) => {
  const r = erreurOpenAI(statut, message, code);
  for (const [k, v] of Object.entries(LECTURE)) r.headers.set(k, v);
  return r;
};

/** Identifiant : dernier morceau de l'adresse, ou paramètre « id » posé par la règle de vercel.json. */
function idDe(request) {
  const url = new URL(request.url, "https://x");
  return url.searchParams.get("id") || url.pathname.split("/").filter(Boolean).pop() || "";
}

/** Fin du lien : la durée demandée, bornée (plus courte pendant un essai). */
function finDe(jours, qui, r, maintenant) {
  const max = qui.type === "essai" ? r.essaiPartageJours : r.licencePartageJours;
  return maintenant + Math.min(Math.max(1, Math.floor(Number(jours) || 30)), max) * 86400;
}

async function lireCorps(request, r) {
  const brut = await request.text().catch(() => "");
  if (brut.length > r.partageMaxCaracteres) return { refus: erreurOpenAI(413, "Page trop lourde pour être partagée par un lien (2 Mo au plus).", "trop_lourde") };
  try {
    const corps = JSON.parse(brut);
    if (corps && typeof corps === "object") return { corps };
  } catch { /* refus ci-dessous */ }
  return { refus: erreurOpenAI(400, "Requête invalide.") };
}

function appelant(request, r, maintenant) {
  const qui = identifier(request.headers.get("authorization") || "", r, maintenant);
  if (!qui.erreur) return { qui };
  const fini = qui.code === "essai_termine";
  return { refus: erreurOpenAI(401, fini ? "L'essai est terminé : le partage par lien demande une licence. Les liens déjà envoyés restent ouverts jusqu'à leur date de fin." : qui.erreur, qui.code) };
}

async function compter(qui, r, store, maintenant) {
  const max = qui.type === "essai" ? r.essaiPartagesParJour : r.licencePartagesParJour;
  const cle = `quota-partages/${jour(maintenant)}/${empreinte(r.secret, qui.sujet)}`;
  const deja = (await store.lire(cle)) || 0;
  if (deja >= max) return erreurOpenAI(429, `Quota du jour atteint (${max} liens créés ou mis à jour). Le partage revient demain.`, "quota");
  await store.ajouter(cle, { fin: (Math.floor(maintenant / 86400) + 2) * 86400 });
  return null;
}

export async function creer(request, { env, store, maintenant }) {
  const r = reglages(env);
  if (!r.secret) return erreurOpenAI(503, "Passerelle non configurée.");
  const { qui, refus } = appelant(request, r, maintenant);
  if (refus) return refus;
  const { corps, refus: illisible } = await lireCorps(request, r);
  if (illisible) return illisible;
  if (!CONTENU.test(String(corps.contenu || ""))) return erreurOpenAI(400, "Page chiffrée absente.");
  const plein = await compter(qui, r, store, maintenant);
  if (plein) return plein;
  const id = nouvelId(r.secret);
  const fin = finDe(corps.jours, qui, r, maintenant);
  if (!(await garder(store, id, { contenu: corps.contenu, fin }))) return enPanne();
  return json({ id, gestion: cleGestion(r.secret, id), fin }, 201);
}

export async function lire(request, { env, store, maintenant }) {
  const r = reglages(env);
  const id = idDe(request);
  if (!idValide(r.secret, id)) return refusLecture(404, "inconnu", "Lien inconnu.");
  const page = await chercher(store, id);
  if (page === FERME) return refusLecture(503, "indisponible", PANNE);
  if (!page) return refusLecture(404, "inconnu", "Lien inconnu.");
  if (page.fin && !page.arret && page.fin <= maintenant) {
    await store.ecrire(cleStockage(id), { arret: "fin" }); // contenu effacé à la première visite après la fin
    return refusLecture(410, "fin", "Ce lien a pris fin.");
  }
  if (page.arret) return refusLecture(410, page.arret, "Cette page n'est plus partagée.");
  // Une minute dans le cache du réseau de Vercel : une page très lue ne coûte qu'une lecture par minute.
  return json({ contenu: page.contenu, fin: page.fin }, 200, {
    ...LECTURE, "vercel-cdn-cache-control": `public, max-age=${Math.min(60, page.fin - maintenant)}`,
  });
}

/** Clé de gestion remise à la création, en en-tête. */
function gere(request, r, id) {
  const recue = Buffer.from(request.headers.get("x-ragoria-gestion") || "");
  return idValide(r.secret, id) && egal(recue, Buffer.from(cleGestion(r.secret, id)));
}

export async function modifier(request, { env, store, maintenant }) {
  const r = reglages(env);
  const id = idDe(request);
  if (!gere(request, r, id)) return erreurOpenAI(404, "Lien inconnu.", "inconnu");
  const { qui, refus } = appelant(request, r, maintenant);
  if (refus) return refus;
  const { corps, refus: illisible } = await lireCorps(request, r);
  if (illisible) return illisible;
  if (corps.contenu !== undefined && !CONTENU.test(String(corps.contenu))) return erreurOpenAI(400, "Page chiffrée invalide.");
  const page = await chercher(store, id);
  if (page === FERME) return enPanne();
  if (!page || page.arret || page.fin <= maintenant) return erreurOpenAI(410, "Ce lien est arrêté : créez-en un nouveau.", "arrete");
  const plein = await compter(qui, r, store, maintenant);
  if (plein) return plein;
  const fin = corps.jours === undefined ? page.fin : finDe(corps.jours, qui, r, maintenant);
  if (!(await garder(store, id, { contenu: corps.contenu ?? page.contenu, fin }))) return enPanne();
  return json({ fin });
}

export async function arreter(request, { env, store }) {
  const r = reglages(env);
  const id = idDe(request);
  if (!gere(request, r, id)) return erreurOpenAI(404, "Lien inconnu.", "inconnu");
  // Le contenu chiffré est remplacé, pas seulement masqué.
  if (!(await garder(store, id, { arret: "arrete" }))) return enPanne();
  return new Response(null, { status: 204, headers: { "cache-control": "no-store" } });
}

/** Retrait par Archivexa après un signalement (page d'administration) : le lien entier ou son identifiant.
 *  true : retirée ; false : aucune page ; null : l'espace de stockage ne répond pas, rien n'est retiré. */
export async function retirer(lien, { env, store }) {
  const id = (String(lien || "").match(/[A-Za-z0-9_-]{22}(?=$|[#?/])/) || [""])[0];
  if (!idValide(env.PASSERELLE_SECRET || "", id)) return false;
  const page = await chercher(store, id);
  if (page === FERME) return null;
  if (!page) return false;
  return (await garder(store, id, { arret: "retire" })) || null;
}
