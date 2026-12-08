// Cœur de la passerelle (ADR-0035) : quotas, relais entre fournisseurs, aucun contenu conservé.
// Dépendances injectées (stockage des compteurs, fetch, horloge) : testable sans réseau.
import { createHash } from "node:crypto";
import { fournisseurs } from "./config.js";
import { signerEssai, verifierJeton } from "./jetons.js";

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export function reglages(env) {
  return {
    secret: env.PASSERELLE_SECRET || "",
    clePubliqueEditeur: env.ARCHIVEXA_CLE_PUBLIQUE || "",
    essaiJours: Number(env.ESSAI_JOURS || 7),
    essaiParJour: Number(env.ESSAI_QUESTIONS_PAR_JOUR || 10),
    licenceParJour: Number(env.LICENCE_QUESTIONS_PAR_JOUR || 10),
    essaiAudioParJour: Number(env.ESSAI_AUDIO_PAR_JOUR || 60),
    licenceAudioParJour: Number(env.LICENCE_AUDIO_PAR_JOUR || 60),
    inscriptionsParIpParJour: Number(env.INSCRIPTIONS_PAR_IP_PAR_JOUR || 5),
    maxJetonsReponse: Number(env.MAX_JETONS_REPONSE || 1024),
    maxCaracteres: Number(env.MAX_CARACTERES_DEMANDE || 60000),
  };
}

const jour = (t) => new Date(t * 1000).toISOString().slice(0, 10);
const empreinte = (secret, v) => createHash("sha256").update(`${secret}|${v}`).digest("hex").slice(0, 32);

function erreurOpenAI(statut, message, code) {
  return new Response(JSON.stringify({ error: { message, type: "ragoria_passerelle", code: code || null } }), {
    status: statut, headers: { "content-type": "application/json; charset=utf-8", "cache-control": "no-store" },
  });
}

/** POST /v1/essai : jeton d'essai pour une installation (7 jours, inscriptions limitées par adresse). */
export async function inscrireEssai(request, { env, store, maintenant }) {
  const r = reglages(env);
  if (!r.secret) return erreurOpenAI(503, "Passerelle non configurée.");
  let corps;
  try { corps = await request.json(); } catch { return erreurOpenAI(400, "Requête invalide."); }
  if (!corps || !UUID.test(String(corps.installation || ""))) return erreurOpenAI(400, "Identifiant d'installation invalide.");
  const ip = (request.headers.get("x-forwarded-for") || "").split(",")[0].trim() || "inconnue";
  const cleIp = `inscriptions/${jour(maintenant)}/${empreinte(r.secret, ip)}`; // adresse jamais stockée en clair
  const deja = await store.lire(cleIp);
  if ((deja || 0) >= r.inscriptionsParIpParJour) return erreurOpenAI(429, "Trop d'essais demandés depuis cette adresse aujourd'hui.", "inscriptions");
  await store.ecrire(cleIp, (deja || 0) + 1);
  return new Response(JSON.stringify({ jeton: signerEssai(r.secret, corps.installation, maintenant, r.essaiJours), jours: r.essaiJours }), {
    headers: { "content-type": "application/json; charset=utf-8", "cache-control": "no-store" },
  });
}

/** GET /v1/models : contrôle du jeton par Ragoria (bouton « Tester » de l'administration). */
export function modeles(request, { env, maintenant }) {
  const r = reglages(env);
  const auth = request.headers.get("authorization") || "";
  const qui = verifierJeton(auth.replace(/^Bearer\s+/i, ""), { secret: r.secret, clePubliqueEditeur: r.clePubliqueEditeur, maintenant });
  if (qui.erreur) return erreurOpenAI(401, qui.erreur, qui.code);
  return new Response(JSON.stringify({ object: "list", data: [{ id: "IA en ligne Archivexa", object: "model", owned_by: "archivexa" }] }), {
    status: 200, headers: { "content-type": "application/json; charset=utf-8", "cache-control": "no-store" },
  });
}

/** POST /v1/chat/completions : interface compatible OpenAI, relais vers le premier fournisseur disponible. */
export async function completer(request, { env, store, fetchFn, maintenant }) {
  const r = reglages(env);
  const auth = request.headers.get("authorization") || "";
  const qui = verifierJeton(auth.replace(/^Bearer\s+/i, ""), { secret: r.secret, clePubliqueEditeur: r.clePubliqueEditeur, maintenant });
  if (qui.erreur) return erreurOpenAI(401, qui.code === "essai_termine" ? "L'essai de l'IA en ligne est terminé. Contactez Archivexa pour une licence." : qui.erreur, qui.code);

  let corps;
  try { corps = await request.json(); } catch { return erreurOpenAI(400, "Requête invalide."); }
  if (!corps || !Array.isArray(corps.messages) || !corps.messages.length) return erreurOpenAI(400, "Messages absents.");
  const taille = JSON.stringify(corps.messages).length;
  if (taille > r.maxCaracteres) return erreurOpenAI(413, "Demande trop longue.");

  const quota = qui.type === "essai" ? r.essaiParJour : r.licenceParJour;
  const cleQuota = `quota/${jour(maintenant)}/${empreinte(r.secret, qui.sujet)}`;
  const utilise = (await store.lire(cleQuota)) || 0;
  if (utilise >= quota) return erreurOpenAI(429, `Quota du jour atteint (${quota} questions). L'IA en ligne revient demain.`, "quota");

  const demande = {
    messages: corps.messages,
    stream: corps.stream !== false,
    max_tokens: Math.min(Number(corps.max_tokens) || r.maxJetonsReponse, r.maxJetonsReponse),
    ...(typeof corps.temperature === "number" ? { temperature: corps.temperature } : {}),
    ...(corps.stream !== false ? { stream_options: { include_usage: true } } : {}),
  };
  for (const f of await fournisseurs(env, store)) {
    const clePause = `pause/${f.nom}`;
    if (((await store.lire(clePause)) || 0) > maintenant) continue; // fournisseur mis de côté jusqu'à cette heure
    let rep;
    try {
      rep = await fetchFn(`${f.url}/chat/completions`, {
        method: "POST",
        headers: { authorization: `Bearer ${f.valeurCle}`, "content-type": "application/json",
                   "x-title": "Ragoria", "http-referer": "https://ragoria.vercel.app" },
        // « parametres » : réglages propres au modèle (ex. reasoning_effort), fixés par Archivexa.
        body: JSON.stringify({ ...demande, ...(f.parametres || {}), model: f.modele }),
      });
    } catch {
      continue; // réseau : fournisseur suivant
    }
    if (rep.ok) {
      await store.ecrire(cleQuota, utilise + 1);
      return new Response(rep.body, {
        status: 200,
        headers: { "content-type": rep.headers.get("content-type") || "application/json", "cache-control": "no-store",
                   "x-ragoria-fournisseur": f.nom, "x-ragoria-restant": String(quota - utilise - 1) },
      });
    }
    if (rep.status === 429 || rep.status === 402) await store.ecrire(clePause, finDePause(rep, maintenant));
    try { await rep.body?.cancel(); } catch { /* corps déjà fermé */ }
  }
  return erreurOpenAI(503, "L'IA en ligne est momentanément indisponible (offres gratuites épuisées). Réessayez plus tard ou utilisez l'IA locale.", "indisponible");
}

const AUDIO_MAX_OCTETS = 4 * 1024 * 1024; // limite des fonctions Vercel : 4,5 Mo par requête
const AUDIO_EXTENSIONS = /\.(webm|ogg|wav|mp3|mp4|m4a|mpeg|mpga|flac)$/i;
const AUDIO_TYPES = /^audio\/(webm|ogg|wav|x-wav|wave|mpeg|mp3|mp4|m4a|x-m4a|flac)(;.*)?$/i;

/** POST /v1/audio/transcriptions : voix → texte (ADR-0036), format compatible OpenAI (multipart :
 *  file, language). Relais vers les fournisseurs dotés d'un « modèle audio » ; ni son ni texte conservés. */
export async function transcrire(request, { env, store, fetchFn, maintenant }) {
  const r = reglages(env);
  const auth = request.headers.get("authorization") || "";
  const qui = verifierJeton(auth.replace(/^Bearer\s+/i, ""), { secret: r.secret, clePubliqueEditeur: r.clePubliqueEditeur, maintenant });
  if (qui.erreur) return erreurOpenAI(401, qui.code === "essai_termine" ? "L'essai de l'IA en ligne est terminé. Contactez Archivexa pour une licence." : qui.erreur, qui.code);

  const longueur = Number(request.headers.get("content-length") || 0);
  if (longueur > AUDIO_MAX_OCTETS + 64 * 1024) return erreurOpenAI(413, "Enregistrement trop long (60 secondes au plus).");
  let formulaire;
  try { formulaire = await request.formData(); } catch { return erreurOpenAI(400, "Requête invalide (multipart attendu)."); }
  const fichier = formulaire.get("file");
  if (!fichier || typeof fichier === "string" || !fichier.size) return erreurOpenAI(400, "Enregistrement absent.");
  if (fichier.size > AUDIO_MAX_OCTETS) return erreurOpenAI(413, "Enregistrement trop long (60 secondes au plus).");
  if (!AUDIO_TYPES.test(fichier.type || "") && !AUDIO_EXTENSIONS.test(fichier.name || "")) return erreurOpenAI(415, "Format audio non pris en charge.");
  const langue = String(formulaire.get("language") || "fr").toLowerCase();
  if (!/^[a-z]{2}$/.test(langue)) return erreurOpenAI(400, "Langue invalide.");

  const quota = qui.type === "essai" ? r.essaiAudioParJour : r.licenceAudioParJour;
  const cleQuota = `quota-audio/${jour(maintenant)}/${empreinte(r.secret, qui.sujet)}`;
  const utilise = (await store.lire(cleQuota)) || 0;
  if (utilise >= quota) return erreurOpenAI(429, `Quota du jour atteint (${quota} dictées). La dictée revient demain.`, "quota");

  const nom = AUDIO_EXTENSIONS.test(fichier.name || "") ? fichier.name : `voix.${(fichier.type.match(/audio\/(?:x-)?(\w+)/) || [, "webm"])[1]}`;
  for (const f of (await fournisseurs(env, store)).filter((x) => x.modeleAudio)) {
    const clePause = `pause/${f.nom}/audio`;
    if (((await store.lire(clePause)) || 0) > maintenant) continue;
    const envoi = new FormData();
    envoi.append("file", fichier, nom);
    envoi.append("model", f.modeleAudio);
    envoi.append("language", langue);
    envoi.append("response_format", "json");
    envoi.append("temperature", "0");
    let rep;
    try {
      rep = await fetchFn(`${f.url}/audio/transcriptions`, { method: "POST", headers: { authorization: `Bearer ${f.valeurCle}` }, body: envoi });
    } catch {
      continue;
    }
    if (rep.ok) {
      let texte;
      try { texte = (await rep.json()).text; } catch { texte = undefined; }
      if (typeof texte !== "string") continue;
      await store.ecrire(cleQuota, utilise + 1);
      return new Response(JSON.stringify({ text: texte.trim() }), {
        headers: { "content-type": "application/json; charset=utf-8", "cache-control": "no-store",
                   "x-ragoria-fournisseur": f.nom, "x-ragoria-restant": String(quota - utilise - 1) },
      });
    }
    if (rep.status === 429 || rep.status === 402) await store.ecrire(clePause, finDePause(rep, maintenant));
    try { await rep.body?.cancel(); } catch { /* corps déjà fermé */ }
  }
  return erreurOpenAI(503, "La dictée en ligne est momentanément indisponible. Réessayez plus tard ou tapez votre question.", "indisponible");
}

/** Refus pour quota : limite par minute (Retry-After court) → pause brève ; sinon → jusqu'au lendemain (UTC). */
function finDePause(rep, maintenant) {
  const lendemain = (Math.floor(maintenant / 86400) + 1) * 86400;
  const attente = Number(rep.headers.get("retry-after"));
  if (rep.status === 429 && Number.isFinite(attente) && attente > 0) return Math.min(maintenant + Math.ceil(attente), lendemain);
  return lendemain;
}

/** GET /v1/etat : configuration visible sans aucun secret. */
export async function etat(env, store) {
  const r = reglages(env);
  const liste = await fournisseurs(env, store);
  return new Response(JSON.stringify({
    pret: Boolean(r.secret) && liste.length > 0,
    fournisseurs: liste.map((f) => f.nom),
    dictee: liste.some((f) => f.modeleAudio),
    licences: Boolean(r.clePubliqueEditeur),
    essai: { jours: r.essaiJours, questions_par_jour: r.essaiParJour },
  }), { headers: { "content-type": "application/json; charset=utf-8", "cache-control": "no-store" } });
}
