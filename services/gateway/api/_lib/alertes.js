// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Prévenir l'équipe sur son téléphone quand un client écrit (ADR-0135) : notification du navigateur (Web Push, RFC 8030 et
// 8292). Aucun service à ouvrir, aucune clé à régler : la paire VAPID est tirée une fois et gardée chiffrée. La
// notification ne contient rien : ni nom, ni message. Elle dit seulement qu'il faut ouvrir la page.
import { createHash, createPrivateKey, createPublicKey, generateKeyPairSync, sign } from "node:crypto";
import { chiffrer, dechiffrer } from "./config.js";

const CLE = "alertes/cle", ABONNES = "alertes/abonnes";
const SUJET = "mailto:read.archicorp@gmail.com";
const MAX = 6;
// Les services de notification des navigateurs, et eux seuls : la page ne peut pas faire appeler une autre adresse.
const HOTES = [/^fcm\.googleapis\.com$/, /^updates\.push\.services\.mozilla\.com$/, /^[\w-]+\.push\.apple\.com$/, /^[\w.-]+\.notify\.windows\.com$/];

const b64u = (b) => Buffer.from(b).toString("base64url");

/** La paire de clés, tirée à la première demande. */
async function paire(env, store) {
  const deja = await store.lire(CLE, { sur: true });
  if (deja) return dechiffrer(deja, env.PASSERELLE_SECRET);
  const { privateKey } = generateKeyPairSync("ec", { namedCurve: "prime256v1" });
  const jwk = privateKey.export({ format: "jwk" });
  await store.ecrire(CLE, chiffrer(jwk, env.PASSERELLE_SECRET));
  return jwk;
}

/** La clé publique, telle que le navigateur la demande (point non compressé, base64url). */
export async function clePublique(env, store) {
  const { x, y } = await paire(env, store);
  return b64u(Buffer.concat([Buffer.from([4]), Buffer.from(x, "base64url"), Buffer.from(y, "base64url")]));
}

export const adresseValide = (u) => {
  try {
    const a = new URL(u);
    return a.protocol === "https:" && !a.username && !a.port && String(u).length < 800 && HOTES.some((h) => h.test(a.hostname));
  } catch { return false; }
};

const nomDe = (adresse) => createHash("sha256").update(adresse).digest("hex").slice(0, 16);

/** Ajoute ou retire un appareil. Rend la liste des appareils prévenus, sans leur adresse. */
export async function abonner(store, { adresse, appareil, retirer }, maintenant) {
  const liste = ((await store.lire(ABONNES, { sur: true })) || []).filter((a) => a.id !== (retirer || nomDe(adresse)));
  if (!retirer) liste.unshift({ id: nomDe(adresse), adresse, appareil: String(appareil || "Appareil").slice(0, 60), depuis: maintenant });
  await store.ecrire(ABONNES, liste.slice(0, MAX));
  return liste.slice(0, MAX).map(({ id, appareil: nom, depuis }) => ({ id, appareil: nom, depuis }));
}

export const appareils = async (store) => ((await store.lire(ABONNES)) || []).map(({ id, appareil, depuis }) => ({ id, appareil, depuis }));

/** Prévient chaque appareil. Ne lève jamais : une alerte perdue ne doit pas faire perdre la demande d'un client. */
export async function prevenir(env, store, { fetchFn, maintenant }) {
  try {
    const liste = (await store.lire(ABONNES)) || [];
    if (!liste.length) return 0;
    const jwk = await paire(env, store), privee = createPrivateKey({ key: jwk, format: "jwk" });
    const k = await clePublique(env, store);
    const rendus = await Promise.all(liste.map(async (a) => {
      const corps = `${b64u(JSON.stringify({ typ: "JWT", alg: "ES256" }))}.${b64u(JSON.stringify({ aud: new URL(a.adresse).origin, exp: maintenant + 12 * 3600, sub: SUJET }))}`;
      const t = `${corps}.${b64u(sign("sha256", Buffer.from(corps), { key: privee, dsaEncoding: "ieee-p1363" }))}`;
      try {
        const r = await fetchFn(a.adresse, { method: "POST", headers: { ttl: "86400", urgency: "high", authorization: `vapid t=${t}, k=${k}` }, signal: AbortSignal.timeout(6000) });
        return r.status;
      } catch { return 0; }
    }));
    const partis = liste.filter((_, i) => rendus[i] === 404 || rendus[i] === 410); // notification coupée, navigateur effacé
    if (partis.length) await store.ecrire(ABONNES, liste.filter((a) => !partis.includes(a)));
    return rendus.filter((s) => s >= 200 && s < 300).length;
  } catch (e) {
    console.error("alerte :", e.message);
    return 0;
  }
}

/** Pour les essais : la clé publique au format attendu par crypto.verify. */
export const publiqueDe = (jwk) => createPublicKey({ key: { kty: "EC", crv: "P-256", x: jwk.x, y: jwk.y }, format: "jwk" });
