// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Prévenir l'équipe sur son téléphone quand un client écrit (ADR-0135) ou qu'un poste tombe en panne (ADR-0136) :
// notification du navigateur (Web Push, RFC 8030, 8291 et 8292). Aucun service à ouvrir, aucune clé à régler : la paire VAPID
// est tirée une fois et gardée chiffrée. La notification ne dit ni qui, ni quoi : seulement « une demande » ou « un poste »,
// et même ce mot est chiffré pour l'appareil qui le reçoit.
import { createCipheriv, createECDH, createHash, createHmac, createPrivateKey, createPublicKey, generateKeyPairSync, randomBytes, sign } from "node:crypto";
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

/** Les deux clés que le navigateur donne avec son adresse : sa clé publique, et un secret partagé. */
const clesValides = (c) => {
  try {
    const p = Buffer.from(c.p256dh, "base64url"), a = Buffer.from(c.auth, "base64url");
    return p.length === 65 && p[0] === 4 && a.length === 16 ? { p256dh: b64u(p), auth: b64u(a) } : null;
  } catch { return null; }
};

const hmac = (cle, ...morceaux) => createHmac("sha256", cle).update(Buffer.concat(morceaux.map((m) => Buffer.from(m)))).digest();
/** Chiffre un mot pour un seul appareil (RFC 8291, aes128gcm). `sel` et `ephemere` : fixés par les essais seulement. */
export function sceller(mot, { p256dh, auth }, { sel = randomBytes(16), ephemere } = {}) {
  const e = createECDH("prime256v1");
  if (ephemere) e.setPrivateKey(ephemere); else e.generateKeys();
  const ua = Buffer.from(p256dh, "base64url"), nous = e.getPublicKey(), un = Buffer.from([1]);
  const ikm = hmac(hmac(Buffer.from(auth, "base64url"), e.computeSecret(ua)), "WebPush: info\0", ua, nous, un);
  const prk = hmac(sel, ikm), cle = hmac(prk, "Content-Encoding: aes128gcm\0", un).subarray(0, 16), iv = hmac(prk, "Content-Encoding: nonce\0", un).subarray(0, 12);
  const c = createCipheriv("aes-128-gcm", cle, iv), clair = Buffer.concat([Buffer.from(mot), Buffer.from([2])]); // 2 : dernier morceau
  return Buffer.concat([sel, Buffer.from([0, 0, 16, 0, nous.length]), nous, c.update(clair), c.final(), c.getAuthTag()]);
}

const nomDe = (adresse) => createHash("sha256").update(adresse).digest("hex").slice(0, 16);

/** Ce que la page voit d'un appareil. `complet` : il a donné ses clés, donc il saura dire de quoi il s'agit. */
const vue = ({ id, appareil, depuis, cles }) => ({ id, appareil, depuis, complet: Boolean(cles) });

/** Ajoute ou retire un appareil. Rend la liste des appareils prévenus, sans leur adresse. */
export async function abonner(store, { adresse, appareil, cles, retirer }, maintenant) {
  const liste = ((await store.lire(ABONNES, { sur: true })) || []).filter((a) => a.id !== (retirer || nomDe(adresse)));
  if (!retirer) liste.unshift({ id: nomDe(adresse), adresse, appareil: String(appareil || "Appareil").slice(0, 60), depuis: maintenant, cles: clesValides(cles) });
  await store.ecrire(ABONNES, liste.slice(0, MAX));
  return liste.slice(0, MAX).map(vue);
}

export const appareils = async (store) => ((await store.lire(ABONNES)) || []).map(vue);

/** Prévient chaque appareil : « demande », « poste » ou « copie ». Ne lève jamais : une alerte perdue ne doit pas faire perdre la demande
 *  d'un client. Un appareil inscrit avant les clés ne reçoit qu'une alerte vide, qui veut dire « une demande ». */
export async function prevenir(env, store, { fetchFn, maintenant }, quoi = "demande") {
  try {
    const tous = (await store.lire(ABONNES)) || [], liste = tous.filter((a) => a.cles || quoi === "demande");
    if (!liste.length) return 0;
    const jwk = await paire(env, store), privee = createPrivateKey({ key: jwk, format: "jwk" });
    const k = await clePublique(env, store);
    const rendus = await Promise.all(liste.map(async (a) => {
      const jeton = `${b64u(JSON.stringify({ typ: "JWT", alg: "ES256" }))}.${b64u(JSON.stringify({ aud: new URL(a.adresse).origin, exp: maintenant + 12 * 3600, sub: SUJET }))}`;
      const t = `${jeton}.${b64u(sign("sha256", Buffer.from(jeton), { key: privee, dsaEncoding: "ieee-p1363" }))}`;
      try {
        const corps = a.cles ? { body: sceller(JSON.stringify({ quoi }), a.cles), type: { "content-type": "application/octet-stream", "content-encoding": "aes128gcm" } } : {};
        const r = await fetchFn(a.adresse, { method: "POST", headers: { ttl: "86400", urgency: "high", authorization: `vapid t=${t}, k=${k}`, ...corps.type }, body: corps.body, signal: AbortSignal.timeout(6000) });
        return r.status;
      } catch { return 0; }
    }));
    const partis = liste.filter((_, i) => rendus[i] === 404 || rendus[i] === 410); // notification coupée, navigateur effacé
    if (partis.length) await store.ecrire(ABONNES, tous.filter((a) => !partis.includes(a)));
    return rendus.filter((s) => s >= 200 && s < 300).length;
  } catch (e) {
    console.error("alerte :", e.message);
    return 0;
  }
}

/** Pour les essais : la clé publique au format attendu par crypto.verify. */
export const publiqueDe = (jwk) => createPublicKey({ key: { kty: "EC", crv: "P-256", x: jwk.x, y: jwk.y }, format: "jwk" });
