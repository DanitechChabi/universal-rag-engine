// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Client SasPay minimal (ADR-0079), d'après la documentation officielle https://docs.saspay.me/ :
//   POST /checkout-sessions/            crée une page de paiement hébergée (montant, devise, client)
//   GET  /checkout-sessions/{id}/status/ revérifie le paiement auprès de l'opérateur (PAID, PENDING…)
//   GET  /checkout-sessions/{id}/        détail de la session (paid_at)
//   Notifications : en-têtes X-Webhook-Signature (HMAC-SHA256 hexadécimal de « horodatage.corps »)
//   et X-Webhook-Timestamp (secondes Unix), à rejeter au-delà de 5 minutes.
// Réglages Vercel (jamais dans le code) : SASPAY_SECRET_KEY, SASPAY_WEBHOOK_SECRET ; SASPAY_API vaut
// le bac à sable tant qu'il n'est pas réglé sur https://api.saspay.me/api/v1.
import crypto from "node:crypto";

export const BAC_A_SABLE = "https://sandbox-api.saspay.me/api/v1";
export const REEL = "https://api.saspay.me/api/v1";
const DELAI_MS = 15_000;

export function reglagesSaspay(env = process.env) {
  const api = (env.SASPAY_API || BAC_A_SABLE).replace(/\/+$/, "");
  return { api, cle: env.SASPAY_SECRET_KEY || "", secret: env.SASPAY_WEBHOOK_SECRET || "", bacASable: api !== REEL };
}

export class ErreurSaspay extends Error {
  constructor(message, statut) {
    super(message);
    this.statut = statut;
  }
}

/** Appel authentifié ; la documentation annonce l'enveloppe {success, data, code}, ses exemples la
 * montrent parfois absente : on accepte les deux. */
export async function appel(reglages, methode, chemin, corps) {
  const r = await fetch(`${reglages.api}${chemin}`, {
    method: methode,
    headers: {
      authorization: `Bearer ${reglages.cle}`,
      accept: "application/json",
      ...(corps ? { "content-type": "application/json" } : {}),
    },
    body: corps ? JSON.stringify(corps) : undefined,
    signal: AbortSignal.timeout(DELAI_MS),
  });
  let j = null;
  try {
    j = await r.json();
  } catch {
    /* réponse vide ou non JSON */
  }
  if (!r.ok || j?.success === false) {
    const e = j?.error || j || {};
    // Jamais la clé ni le corps complet dans le message : seulement le code et la raison de SasPay.
    throw new ErreurSaspay(`SasPay ${r.status}${e.code ? ` ${e.code}` : ""}${e.message ? ` : ${String(e.message).slice(0, 160)}` : ""}`, r.status);
  }
  return j && typeof j === "object" && "data" in j && "success" in j ? j.data : j;
}

export function creerSession(reglages, { montant, devise, email, nom, description, retour, metadata }) {
  return appel(reglages, "POST", "/checkout-sessions/", {
    amount: montant.toFixed(2),
    currency: devise,
    customer_email: email,
    customer_name: nom,
    description,
    return_url: retour,
    metadata,
  });
}

export function statutSession(reglages, id) {
  return appel(reglages, "GET", `/checkout-sessions/${encodeURIComponent(id)}/status/`);
}

export function detailSession(reglages, id) {
  return appel(reglages, "GET", `/checkout-sessions/${encodeURIComponent(id)}/`);
}

/** Notification authentique et récente ? Calcul sur le corps brut, comparaison en temps constant. */
export function notificationValide(corpsBrut, horodatage, signature, secret, maintenant = Date.now()) {
  if (!secret || !horodatage || !signature || !/^\d{1,12}$/.test(horodatage)) return false;
  if (Math.abs(maintenant / 1000 - Number(horodatage)) > 300) return false;
  const attendue = crypto.createHmac("sha256", secret).update(`${horodatage}.${corpsBrut}`).digest("hex");
  const a = Buffer.from(attendue);
  const b = Buffer.from(String(signature).trim().toLowerCase());
  return a.length === b.length && crypto.timingSafeEqual(a, b);
}
