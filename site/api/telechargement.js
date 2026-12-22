// Formulaire de téléchargement : enregistre le profil dans un espace privé (Vercel Blob « ragoria-prospects »)
// puis remet l'adresse de l'installateur Windows (dernière version publiée par GitHub, ADR-0098 ; à défaut,
// réglage RAGORIA_DOWNLOAD_URL) ou de l'application Android (ADR-0050 : fichier du site, sauf réglage
// RAGORIA_ANDROID_URL). GET : versions proposées, sans adresse. PUT : publication, réservée à GitHub.
import { exists, putPrivate } from "./_blob.js";
import { json, valider } from "./_prospects.js";
import { annoncer, derniere, jetonGithub, lienInstallateur, ouvrir } from "./_publication.js";

const ID = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;

/** Espace de stockage qui refuse de répondre (offre gratuite dépassée, panne) : le visiteur le sait tout de suite. */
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
  if (d) return { plateforme: "windows", version: d.version, url: await lienInstallateur(d), compte: true };
  return { plateforme: "windows", url: process.env.RAGORIA_DOWNLOAD_URL, version: process.env.RAGORIA_DOWNLOAD_VERSION || "" };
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

/** Trace d'un téléchargement ; « windows- » dans le nom compte pour le plafond du mois. */
const tracer = (request, c, prospect) =>
  putPrivate(`telechargements/${new Date().toISOString().slice(0, 10)}/${c.compte ? "windows-" : ""}${crypto.randomUUID()}.json`,
    JSON.stringify({ prospect, ...contexte(request, c) }));

const COMPLET = { message: "Trop de téléchargements ce mois-ci. Écrivez-nous : nous vous envoyons l’installateur." };

export async function POST(request) {
  let corps;
  try {
    corps = await request.json();
  } catch {
    return json({ message: "Requête invalide." }, 400);
  }
  const c = await cible(corps).catch(noter("version Windows"));
  if (!c) return json(FERME, 503);
  if (!c.url && !c.compte) return json({ message: "Téléchargement momentanément indisponible." }, 503);

  // Visiteur déjà enregistré sur ce navigateur : on trace le nouveau téléchargement, sans redemander.
  if (corps && typeof corps.retour_id === "string") {
    if (!ID.test(corps.retour_id)) return json({ message: "Requête invalide." }, 400);
    if ((await exists(`prospects/${corps.retour_id}.json`).catch(noter("fiche"))) === false) {
      return json({ message: "Merci de remplir à nouveau le formulaire.", formulaire: true }, 404);
    }
    if (!c.url) return json(COMPLET, 503);
    await tracer(request, c, corps.retour_id).catch(noter("trace"));
    return json({ url: c.url, version: c.version });
  }

  const v = valider(corps);
  if (!v.ok) return json({ message: v.message, champ: v.champ }, 400);
  const id = crypto.randomUUID();
  // L'application Android est un fichier du site : une fiche qui ne s'enregistre pas ne la retient pas.
  await putPrivate(`prospects/${id}.json`, JSON.stringify({ id, ...v.valeur, ...contexte(request, c) }, null, 1)).catch(noter("fiche"));
  if (!c.url) return json(COMPLET, 503);
  if (c.compte) await tracer(request, c, id).catch(noter("trace"));
  return json({ id, url: c.url, version: c.version });
}

/** Publication d'une version par la fabrication GitHub : { etape: "ouvrir" | "annoncer", version, taille, sha256 }. */
export async function PUT(request) {
  if (!(await jetonGithub(request.headers.get("authorization")))) return json({ message: "Réservé à la fabrication de Ragoria." }, 403);
  let corps;
  try {
    corps = await request.json();
  } catch {
    return json({ message: "Requête invalide." }, 400);
  }
  const etape = { ouvrir, annoncer }[corps?.etape];
  if (!etape) return json({ message: "Requête invalide." }, 400);
  const r = await etape(corps);
  return json(r.corps, r.statut);
}

export async function GET() {
  const android = { version: process.env.RAGORIA_ANDROID_VERSION || ANDROID_PAR_DEFAUT.version };
  try {
    return json({ windows: await derniere(), android }, 200, { "cache-control": "public, max-age=60, s-maxage=600" });
  } catch (e) {
    noter("version Windows")(e);
    return json({ windows: null, ferme: true, android }, 200, { "cache-control": "public, max-age=60, s-maxage=60" });
  }
}
