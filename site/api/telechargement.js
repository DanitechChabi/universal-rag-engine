// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Formulaire de téléchargement : garde le profil dans le stockage privé du site (ADR-0102), puis remet l'adresse de
// l'installateur Windows (dernière version du dépôt public de téléchargement) ou de l'application Android (ADR-0050 : fichier du site, sauf réglage RAGORIA_ANDROID_URL). GET : versions proposées.
import { daterAnciennes } from "./_ancien.js";
import { derniere, lien } from "./_installateur.js";
import { finVisiteur, json, valider } from "./_prospects.js";
import { ecrire } from "./_rangement.js";

const ID = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;

/** Aucun installateur à remettre (GitHub ne répond pas, rien de publié) : le visiteur le sait tout de suite. */
const FERME = { message: "Le téléchargement pour Windows est fermé pour le moment. Réessayez plus tard ou écrivez-nous.", ferme: true };
const noter = (quoi) => (e) => (console.error(`telechargement, ${quoi} : ${e.message}`), null);

const ANDROID_PAR_DEFAUT = { url: "/android/ragoria-android.apk", version: "0.3.2" };

/** Fichier proposé selon la plateforme demandée (Windows par défaut). */
async function cible(corps) {
  if (corps && corps.plateforme === "android") {
    return {
      plateforme: "android",
      url: process.env.RAGORIA_ANDROID_URL || ANDROID_PAR_DEFAUT.url,
      version: process.env.RAGORIA_ANDROID_VERSION || ANDROID_PAR_DEFAUT.version,
    };
  }
  const d = await derniere();
  return d && { plateforme: "windows", version: d.version, url: lien(d) };
}

function contexte(request, c) {
  const h = request.headers;
  return {
    date: new Date().toISOString(),
    plateforme: c.plateforme,
    version: c.version,
    pays_detecte: h.get("x-vercel-ip-country") || "",
    ville_detectee: decodeURIComponent(h.get("x-vercel-ip-city") || ""),
    navigateur: (h.get("user-agent") || "").slice(0, 300),
  };
}

/** Trace d'un téléchargement par un visiteur déjà enregistré. */
const tracer = (request, c, prospect) =>
  ecrire(`telechargements/${new Date().toISOString().slice(0, 10)}/${crypto.randomUUID()}`, { prospect, ...contexte(request, c) }, finVisiteur());

export async function POST(request) {
  let corps;
  try {
    corps = await request.json();
  } catch {
    return json({ message: "Requête invalide." }, 400);
  }
  const c = await cible(corps).catch(noter("version Windows"));
  if (!c) return json(FERME, 503);

  // Visiteur déjà enregistré sur ce navigateur : on trace le nouveau téléchargement, sans redemander.
  if (corps && typeof corps.retour_id === "string") {
    if (!ID.test(corps.retour_id)) return json({ message: "Requête invalide." }, 400);
    await tracer(request, c, corps.retour_id).catch(noter("trace"));
    return json({ url: c.url, version: c.version });
  }

  const v = valider(corps);
  if (!v.ok) return json({ message: v.message, champ: v.champ }, 400);
  const id = crypto.randomUUID();
  // Le fichier ne dépend pas du stockage : une fiche qui ne s'enregistre pas ne le retient pas.
  await ecrire(`prospects/${id}`, { id, ...v.valeur, ...contexte(request, c) }, finVisiteur()).catch(noter("fiche"));
  await daterAnciennes().catch(noter("durées"));
  return json({ id, url: c.url, version: c.version });
}

export async function GET() {
  const android = { version: process.env.RAGORIA_ANDROID_VERSION || ANDROID_PAR_DEFAUT.version };
  const windows = await derniere().catch(noter("version Windows"));
  if (windows) return json({ windows, android }, 200, { "cache-control": "public, max-age=60, s-maxage=600" });
  return json({ windows: null, ferme: true, android }, 200, { "cache-control": "public, max-age=60, s-maxage=60" });
}
