// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Fournisseurs d'IA de la passerelle, modifiables depuis la page d'administration (/admin).
// Gardés dans le stockage en ligne (ADR-0102), chiffrés (AES-256-GCM, clé dérivée de PASSERELLE_SECRET) :
// une clé d'API n'y est jamais en clair. Sans configuration enregistrée depuis la page, la liste
// des réglages Vercel (PASSERELLE_FOURNISSEURS) s'applique, comme avant.
import { createCipheriv, createDecipheriv, createHash, randomBytes } from "node:crypto";

const CLE_STOCKAGE = "config/fournisseurs";
const DUREE_CACHE_MS = 20_000;
let cache = null; // { quand, liste, cle, store }

function cleChiffrement(secret) {
  return createHash("sha256").update(`ragoria-config|${secret}`).digest();
}

export function chiffrer(objet, secret) {
  const iv = randomBytes(12);
  const c = createCipheriv("aes-256-gcm", cleChiffrement(secret), iv);
  const corps = Buffer.concat([c.update(JSON.stringify(objet), "utf8"), c.final()]);
  return Buffer.concat([iv, c.getAuthTag(), corps]).toString("base64url");
}

export function dechiffrer(texte, secret) {
  const brut = Buffer.from(texte, "base64url");
  const d = createDecipheriv("aes-256-gcm", cleChiffrement(secret), brut.subarray(0, 12));
  d.setAuthTag(brut.subarray(12, 28));
  return JSON.parse(Buffer.concat([d.update(brut.subarray(28)), d.final()]).toString("utf8"));
}

/** Liste des réglages Vercel : [{nom, url, cle: NOM_DE_VARIABLE, modele, parametres}] → valeurs de clés. */
function depuisReglages(env) {
  let liste = [];
  try { liste = JSON.parse(env.PASSERELLE_FOURNISSEURS || "[]"); } catch { liste = []; }
  return liste
    .filter((f) => f && f.nom && f.url && f.cle && f.modele && env[f.cle])
    .map((f) => ({ nom: f.nom, url: f.url, modele: f.modele, parametres: f.parametres || undefined,
                   modeleAudio: f.modele_audio || undefined,
                   modeleVision: f.modele_vision || undefined,
                   modeleCode: f.modele_code || undefined, valeurCle: env[f.cle] }));
}

function normaliser(f) {
  return { ...f, url: String(f.url).replace(/\/$/, "") };
}

/** Fournisseurs actifs, dans l'ordre du relais : [{nom, url, modele, parametres, modeleAudio, modeleVision, modeleCode, valeurCle}]. */
export async function fournisseurs(env, store, { source = false } = {}) {
  const cle = `${env.PASSERELLE_SECRET}|${env.PASSERELLE_FOURNISSEURS || ""}`;
  if (!source && cache && Date.now() - cache.quand < DUREE_CACHE_MS && cache.cle === cle && cache.store === store) {
    return cache.liste;
  }
  let liste = null;
  let origine = "reglages";
  const stocke = env.PASSERELLE_SECRET ? await store.lire(CLE_STOCKAGE) : null;
  if (typeof stocke === "string") {
    try {
      liste = dechiffrer(stocke, env.PASSERELLE_SECRET);
      origine = "page";
    } catch {
      liste = null; // secret changé ou donnée abîmée : retour aux réglages Vercel
    }
  }
  liste = (liste || depuisReglages(env)).map(normaliser);
  cache = { quand: Date.now(), liste, cle, store };
  return source ? { liste, origine } : liste;
}

export async function enregistrerFournisseurs(env, store, liste) {
  const garde = await store.ecrire(CLE_STOCKAGE, chiffrer(liste, env.PASSERELLE_SECRET));
  cache = null;
  return garde;
}

export function viderCache() {
  cache = null;
}

// Clé du moteur de recherche web (ADR-0056), chiffrée comme celles des fournisseurs. Sans clé
// enregistrée depuis la page, le réglage Vercel TAVILY_API_KEY s'applique ; sans les deux, la
// recherche web est indisponible (refus explicite, jamais d'autre moteur en secours).
const CLE_RECHERCHE = "config/recherche";

export async function cleRecherche(env, store, { source = false } = {}) {
  const stocke = env.PASSERELLE_SECRET ? await store.lire(CLE_RECHERCHE) : null;
  if (typeof stocke === "string") {
    try {
      const v = dechiffrer(stocke, env.PASSERELLE_SECRET);
      if (v && typeof v.cle === "string" && v.cle) return source ? { cle: v.cle, origine: "page" } : v.cle;
    } catch { /* secret changé : retour au réglage Vercel */ }
  }
  const cle = env.TAVILY_API_KEY || "";
  return source ? { cle, origine: cle ? "reglages" : "" } : cle;
}

export async function enregistrerCleRecherche(env, store, cle) {
  return store.ecrire(CLE_RECHERCHE, chiffrer({ cle }, env.PASSERELLE_SECRET));
}
