// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Administration des fournisseurs d'IA (page /admin) : connexion par mot de passe, liste, modification, test.
// - Mot de passe : réglage Vercel ADMIN_MOT_DE_PASSE (12 caractères au moins). Absent : administration fermée (404).
// - Session : cookie HttpOnly, Secure, SameSite=Strict, signé, valable 2 heures.
// - Modifications : en-tête « x-ragoria-admin » exigé en plus du cookie (protection contre les requêtes
//   d'un autre site). Les clés ne sont jamais renvoyées : seulement leurs 4 derniers caractères.
import { createHash, createHmac, timingSafeEqual } from "node:crypto";
import { cleRecherche, enregistrerCleRecherche, enregistrerFournisseurs, fournisseurs } from "./config.js";
import { retirer } from "./partages.js";

const COOKIE = "ragoria_admin";
const DUREE_SESSION = 2 * 3600;
const ESSAIS_MAX = 5; // tentatives de connexion par adresse et par quart d'heure
const NON_GARDE = "Le stockage ne répond pas : rien n'est enregistré. Réessayez dans un instant.";
const NOM = /^[a-z0-9][a-z0-9._-]{0,39}$/i;

export function json(corps, statut = 200, entetes = {}) {
  return new Response(JSON.stringify(corps), {
    status: statut,
    headers: { "content-type": "application/json; charset=utf-8", "cache-control": "no-store", ...entetes },
  });
}

function motDePasse(env) {
  const m = env.ADMIN_MOT_DE_PASSE || "";
  return m.length >= 12 ? m : null;
}

function signature(env, exp) {
  return createHmac("sha256", `admin|${env.PASSERELLE_SECRET}|${motDePasse(env)}`).update(String(exp)).digest("base64url");
}

function egal(a, b) {
  const x = createHash("sha256").update(String(a)).digest();
  const y = createHash("sha256").update(String(b)).digest();
  return timingSafeEqual(x, y);
}

export function sessionValide(request, env, maintenant) {
  if (!motDePasse(env) || !env.PASSERELLE_SECRET) return false;
  const brut = (request.headers.get("cookie") || "").split(/;\s*/).find((c) => c.startsWith(`${COOKIE}=`));
  if (!brut) return false;
  const [exp, sig] = brut.slice(COOKIE.length + 1).split(".");
  return Number(exp) > maintenant && Boolean(sig) && egal(sig, signature(env, exp));
}

export function garde(request, env, maintenant, modification = false) {
  if (!motDePasse(env) || !env.PASSERELLE_SECRET) return json({ message: "Administration désactivée." }, 404);
  if (!sessionValide(request, env, maintenant)) return json({ message: "Connexion requise." }, 401);
  if (modification && request.headers.get("x-ragoria-admin") !== "1") return json({ message: "Requête refusée." }, 403);
  return null;
}

/** POST /api/admin/session {mot_de_passe} : ouvre une session. DELETE : la ferme. */
export async function connexion(request, { env, store, maintenant }) {
  if (!motDePasse(env) || !env.PASSERELLE_SECRET) return json({ message: "Administration désactivée." }, 404);
  const ip = (request.headers.get("x-forwarded-for") || "").split(",")[0].trim() || "inconnue";
  const cle = `admin-essais/${Math.floor(maintenant / 900)}/${createHash("sha256").update(`${env.PASSERELLE_SECRET}|${ip}`).digest("hex").slice(0, 24)}`;
  const essais = (await store.lire(cle)) || 0;
  if (essais >= ESSAIS_MAX) return json({ message: "Trop de tentatives. Réessayez dans un quart d'heure." }, 429);
  let corps;
  try { corps = await request.json(); } catch { return json({ message: "Requête invalide." }, 400); }
  if (!corps || typeof corps.mot_de_passe !== "string" || !egal(corps.mot_de_passe, motDePasse(env))) {
    await store.ajouter(cle, { fin: (Math.floor(maintenant / 900) + 2) * 900 });
    return json({ message: "Mot de passe incorrect." }, 401);
  }
  const exp = maintenant + DUREE_SESSION;
  return json({ ok: true }, 200, {
    "set-cookie": `${COOKIE}=${exp}.${signature(env, exp)}; Path=/; Max-Age=${DUREE_SESSION}; HttpOnly; Secure; SameSite=Strict`,
  });
}

export function deconnexion() {
  return json({ ok: true }, 200, { "set-cookie": `${COOKIE}=; Path=/; Max-Age=0; HttpOnly; Secure; SameSite=Strict` });
}

const apercu = (cle) => (cle ? `…${String(cle).slice(-4)}` : "");

/** GET /api/admin/fournisseurs : liste sans les clés (4 derniers caractères seulement). */
export async function lister(request, { env, store, maintenant }) {
  const refus = garde(request, env, maintenant);
  if (refus) return refus;
  const { liste, origine } = await fournisseurs(env, store, { source: true });
  return json({
    origine, // « page » : enregistrée ici ; « reglages » : liste des réglages Vercel
    fournisseurs: liste.map((f) => ({ nom: f.nom, url: f.url, modele: f.modele, modele_audio: f.modeleAudio || "",
      modele_vision: f.modeleVision || "", modele_code: f.modeleCode || "", parametres: f.parametres || null, cle: apercu(f.valeurCle) })),
  });
}

function adresseValide(texte) {
  try {
    const u = new URL(texte);
    // https uniquement, nom de domaine public (pas d'adresse IP ni de nom local)
    return u.protocol === "https:" && /\.[a-z]{2,}$/i.test(u.hostname) && !/^[\d.]+$/.test(u.hostname) && !u.username && !u.password;
  } catch {
    return false;
  }
}

/** PUT /api/admin/fournisseurs {fournisseurs: [{nom, ancien_nom?, url, modele, modele_audio?, modele_vision?, modele_code?, parametres?, cle?}]}.
 *  Clé vide : celle déjà enregistrée pour ce fournisseur (ancien_nom ou nom) est conservée. */
export async function enregistrer(request, { env, store, maintenant }) {
  const refus = garde(request, env, maintenant, true);
  if (refus) return refus;
  let corps;
  try { corps = await request.json(); } catch { return json({ message: "Requête invalide." }, 400); }
  const entree = corps && Array.isArray(corps.fournisseurs) ? corps.fournisseurs : null;
  if (!entree || entree.length > 20) return json({ message: "Liste invalide (20 fournisseurs au plus)." }, 400);
  const actuels = new Map((await fournisseurs(env, store, { source: true })).liste.map((f) => [f.nom, f.valeurCle]));
  const vus = new Set();
  const liste = [];
  for (const [i, f] of entree.entries()) {
    const ligne = `Ligne ${i + 1}`;
    if (!f || typeof f !== "object") return json({ message: `${ligne} : invalide.` }, 400);
    const nom = String(f.nom || "").trim();
    if (!NOM.test(nom)) return json({ message: `${ligne} : nom invalide (lettres, chiffres, . _ -, 40 caractères au plus).` }, 400);
    if (vus.has(nom.toLowerCase())) return json({ message: `${ligne} : le nom « ${nom} » est déjà utilisé.` }, 400);
    vus.add(nom.toLowerCase());
    const url = String(f.url || "").trim().replace(/\/$/, "");
    if (!adresseValide(url)) return json({ message: `${ligne} : adresse invalide (https://… attendu).` }, 400);
    const modele = String(f.modele || "").trim();
    if (!modele || modele.length > 120) return json({ message: `${ligne} : modèle manquant.` }, 400);
    const modeleAudio = String(f.modele_audio || "").trim();
    if (modeleAudio.length > 120) return json({ message: `${ligne} : modèle audio invalide.` }, 400);
    const modeleVision = String(f.modele_vision || "").trim();
    if (modeleVision.length > 120) return json({ message: `${ligne} : modèle vision invalide.` }, 400);
    const modeleCode = String(f.modele_code || "").trim();
    if (modeleCode.length > 120) return json({ message: `${ligne} : modèle de code invalide.` }, 400);
    let parametres;
    if (f.parametres !== undefined && f.parametres !== null && f.parametres !== "") {
      if (typeof f.parametres !== "object" || Array.isArray(f.parametres) || JSON.stringify(f.parametres).length > 500) {
        return json({ message: `${ligne} : réglages invalides (objet JSON court attendu).` }, 400);
      }
      parametres = f.parametres;
    }
    const nouvelle = typeof f.cle === "string" ? f.cle.trim() : "";
    const valeurCle = nouvelle || actuels.get(String(f.ancien_nom || nom));
    if (!valeurCle) return json({ message: `${ligne} : clé d'API manquante.` }, 400);
    if (valeurCle.length > 500 || /\s/.test(valeurCle)) return json({ message: `${ligne} : clé d'API invalide.` }, 400);
    liste.push({ nom, url, modele, ...(modeleAudio ? { modeleAudio } : {}),
      ...(modeleVision ? { modeleVision } : {}), ...(modeleCode ? { modeleCode } : {}), ...(parametres ? { parametres } : {}), valeurCle });
  }
  if ((await enregistrerFournisseurs(env, store, liste)) === false) return json({ message: NON_GARDE }, 503);
  return json({ ok: true, nombre: liste.length });
}

/** POST /api/admin/tester {url, cle?, nom?} : la clé est-elle acceptée ? Liste des modèles proposés. */
export async function tester(request, { env, store, maintenant, fetchFn }) {
  const refus = garde(request, env, maintenant, true);
  if (refus) return refus;
  let corps;
  try { corps = await request.json(); } catch { return json({ message: "Requête invalide." }, 400); }
  const url = String(corps?.url || "").trim().replace(/\/$/, "");
  if (!adresseValide(url)) return json({ message: "Adresse invalide (https://… attendu)." }, 400);
  let cle = typeof corps.cle === "string" ? corps.cle.trim() : "";
  if (!cle && corps.nom) {
    cle = (await fournisseurs(env, store, { source: true })).liste.find((f) => f.nom === corps.nom)?.valeurCle || "";
  }
  if (!cle) return json({ message: "Clé d'API manquante." }, 400);
  let r;
  try {
    r = await fetchFn(`${url}/models`, { headers: { authorization: `Bearer ${cle}` }, signal: AbortSignal.timeout(10_000) });
  } catch {
    return json({ ok: false, message: "Fournisseur injoignable." });
  }
  if (!r.ok) return json({ ok: false, message: r.status === 401 || r.status === 403 ? "Clé refusée par le fournisseur." : `Réponse du fournisseur : HTTP ${r.status}.` });
  let modeles = [];
  try { modeles = ((await r.json()).data || []).map((m) => m.id).filter((x) => typeof x === "string").sort().slice(0, 200); } catch { modeles = []; }
  return json({ ok: true, message: "Clé acceptée.", modeles });
}

/** GET /api/admin/recherche : clé du moteur de recherche web (4 derniers caractères) et son origine.
 *  PUT {cle} : enregistre la clé (vide : retire celle de la page ; le réglage Vercel reprend la main).
 *  POST {cle?} : teste la clé par une recherche d'un crédit (ADR-0056). */
export async function recherche(request, { env, store, maintenant, fetchFn }) {
  const methode = request.method.toUpperCase();
  const refus = garde(request, env, maintenant, methode !== "GET");
  if (refus) return refus;
  if (methode === "GET") {
    const { cle, origine } = await cleRecherche(env, store, { source: true });
    return json({ origine, cle: apercu(cle) });
  }
  let corps;
  try { corps = await request.json(); } catch { return json({ message: "Requête invalide." }, 400); }
  const saisie = typeof corps?.cle === "string" ? corps.cle.trim() : "";
  if (saisie && (saisie.length > 200 || /\s/.test(saisie))) return json({ message: "Clé invalide." }, 400);
  if (methode === "PUT") {
    if ((await enregistrerCleRecherche(env, store, saisie)) === false) return json({ message: NON_GARDE }, 503);
    return json({ ok: true, message: saisie ? "Clé de recherche enregistrée." : "Clé de la page retirée." });
  }
  const cle = saisie || (await cleRecherche(env, store));
  if (!cle) return json({ message: "Clé manquante." }, 400);
  let r;
  try {
    r = await fetchFn("https://api.tavily.com/search", {
      method: "POST", headers: { authorization: `Bearer ${cle}`, "content-type": "application/json" },
      body: JSON.stringify({ query: "Ragoria", max_results: 1, search_depth: "basic" }), signal: AbortSignal.timeout(10_000),
    });
  } catch {
    return json({ ok: false, message: "Moteur de recherche injoignable." });
  }
  try { await r.body?.cancel(); } catch { /* corps déjà fermé */ }
  if (r.ok) return json({ ok: true, message: "Clé acceptée (1 crédit utilisé)." });
  if (r.status === 401) return json({ ok: false, message: "Clé refusée par le moteur de recherche." });
  if (r.status === 432 || r.status === 433) return json({ ok: false, message: "Crédits du mois épuisés pour cette clé." });
  return json({ ok: false, message: `Réponse du moteur de recherche : HTTP ${r.status}.` });
}

/** POST /api/admin/partages {lien} : retire une page partagée signalée (ADR-0101). Archivexa ne peut pas la lire
 *  sans le lien entier : c'est la personne qui signale qui le donne. */
export async function retirerPartage(request, { env, store, maintenant }) {
  const refus = garde(request, env, maintenant, true);
  if (refus) return refus;
  let corps;
  try { corps = await request.json(); } catch { return json({ message: "Requête invalide." }, 400); }
  const retiree = await retirer(corps?.lien, { env, store });
  if (retiree === null) return json({ message: "L'espace de stockage ne répond pas : la page n'est pas retirée. Réessayez plus tard." }, 503);
  if (!retiree) return json({ message: "Aucune page partagée ne correspond à ce lien." }, 404);
  return json({ ok: true, message: "Page retirée : le lien ne s'ouvre plus." });
}

/** GET /api/admin/stockage : place prise et contenus envoyés dans le mois, face à nos plafonds (ADR-0102). */
export async function stockage(request, { env, store, maintenant }) {
  const refus = garde(request, env, maintenant);
  if (refus) return refus;
  try {
    return json(await store.etat());
  } catch (e) {
    return json({ message: `Le stockage ne répond pas : ${e.message}.` }, 503);
  }
}
