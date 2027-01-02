// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Jetons d'accès à la passerelle (ADR-0035).
//   essai.<données>.<signature>   : HMAC-SHA256 avec PASSERELLE_SECRET, 7 jours, par installation
//   licence.<licence en base64url> : fichier de licence signé (Ed25519) par Archivexa (ADR-0029) ou par sa boutique (ADR-0079)
import { createHmac, createPublicKey, timingSafeEqual, verify } from "node:crypto";

const b64u = (b) => Buffer.from(b).toString("base64url");
const unb64u = (s) => Buffer.from(s, "base64url");

export function signerEssai(secret, installId, maintenant, jours) {
  const donnees = b64u(JSON.stringify({ i: installId, iat: maintenant, exp: maintenant + jours * 86400 }));
  const sig = createHmac("sha256", secret).update(donnees).digest("base64url");
  return `essai.${donnees}.${sig}`;
}

/** Contenu canonique (clés triées, sans espaces), identique à urag_core.licensing.canonical. */
export function canonique(v) {
  if (Array.isArray(v)) return `[${v.map(canonique).join(",")}]`;
  if (v && typeof v === "object") {
    return `{${Object.keys(v).sort().map((k) => `${JSON.stringify(k)}:${canonique(v[k])}`).join(",")}}`;
  }
  return JSON.stringify(v);
}

/** Qui a signé cette licence : « editeur », « boutique », ou null. La clé de la boutique ne signe que des licences
 *  bornées (une échéance, un nombre de personnes), comme dans l'application : urag_core.licensing.verify. */
function signataire(p, signature, clePubliqueEditeur, cleBoutique) {
  const signe = (cle) => {
    try { return verify(null, Buffer.from(canonique(p), "utf8"), createPublicKey(cle), Buffer.from(signature, "base64")); } catch { return false; }
  };
  if (clePubliqueEditeur && signe(clePubliqueEditeur)) return "editeur";
  const bornee = p.issuer === "boutique" && p.license_type === "server" && Number.isInteger(p.max_users) && p.max_users > 0 && /^\d{4}-\d{2}-\d{2}$/.test(p.expires_at || "");
  return cleBoutique && bornee && signe(cleBoutique) ? "boutique" : null;
}

/** Identité de l'appelant, ou { erreur }.
 *  ``sansFin`` : installations dont l'essai ne se termine pas (démonstration publique d'Archivexa,
 *  variable ESSAI_INSTALLATIONS_SANS_FIN) ; mêmes quotas que tout essai.
 *  ``memeFinie`` : accepte un essai ou une licence terminés, pour le service client seulement.
 *  ``retirees`` : licences remboursées ou annulées (LICENCES_RETIREES). */
export function verifierJeton(jeton, { secret, clePubliqueEditeur, cleBoutique, retirees, maintenant, sansFin, memeFinie = false }) {
  if (typeof jeton !== "string") return { erreur: "jeton absent" };
  if (jeton.startsWith("essai.")) {
    const [, donnees, sig] = jeton.split(".");
    if (!donnees || !sig || !secret) return { erreur: "jeton invalide" };
    const attendu = createHmac("sha256", secret).update(donnees).digest();
    const recu = unb64u(sig);
    if (recu.length !== attendu.length || !timingSafeEqual(recu, attendu)) return { erreur: "jeton invalide" };
    let c;
    try { c = JSON.parse(unb64u(donnees).toString()); } catch { return { erreur: "jeton invalide" }; }
    if (!c.i || !Number.isFinite(c.exp)) return { erreur: "jeton invalide" };
    if (c.exp < maintenant && !memeFinie && !sansFin?.has(String(c.i).toLowerCase())) {
      // L'identifiant d'installation (aléatoire, sans donnée personnelle) aide l'exploitant à retrouver la sienne.
      return { erreur: "essai terminé", code: "essai_termine", installation: String(c.i) };
    }
    return { sujet: `essai:${c.i}`, type: "essai" };
  }
  if (jeton.startsWith("licence.")) {
    let doc;
    try { doc = JSON.parse(unb64u(jeton.slice(8)).toString()); } catch { return { erreur: "licence illisible" }; }
    const p = doc && doc.payload;
    if (!p || typeof p !== "object" || Array.isArray(p) || typeof doc.signature !== "string") return { erreur: "licence illisible" };
    if (!p.license_id || !signataire(p, doc.signature, clePubliqueEditeur, cleBoutique)) return { erreur: "licence invalide" };
    const id = String(p.license_id);
    if (!memeFinie && retirees?.has(id)) return { erreur: "Cette licence n'est plus valable. Écrivez à l'équipe Ragoria.", code: "licence_retiree" };
    if (!memeFinie && p.expires_at && new Date(`${p.expires_at}T23:59:59Z`).getTime() / 1000 < maintenant) {
      return { erreur: "La licence est arrivée à sa date de fin. L'IA en ligne reprend dès son renouvellement (Administration, Licence).", code: "licence_expiree" };
    }
    const nombre = Number.isInteger(p.max_users) && p.max_users > 0 ? p.max_users : null;
    return { sujet: `licence:${id}`, type: "licence", licence: { id, utilisateurs: nombre, fin: p.expires_at || null } };
  }
  return { erreur: "jeton invalide" };
}
