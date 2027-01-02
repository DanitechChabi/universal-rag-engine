// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Le site et la passerelle se parlent sans clé (ADR-0135, ADR-0149) : Vercel signe l'identité de chaque fonction en ligne
// (jeton OIDC), et seul le projet attendu, dans l'équipe Archivexa, est reconnu. Même contrôle que services/stockage.
// Ce fichier existe en deux exemplaires identiques (site/api/_identite.js et services/gateway/api/_lib/identite.js).
const EMETTEUR = "https://oidc.vercel.com";
const RELIRE_CLES_S = 60;
// Identifiants publics de Vercel, pas des secrets.
const EQUIPE = { id: "team_JaiynUp49wj9xbS1dMK1CcbT", slug: "archivexa" };
const SITE = "prj_ydCDR2azAS2dcb0SJXT4Zuh08KAx", PASSERELLE = "prj_sY4HlAd2fcfUJVfJIXLZqM2nFbki";

const octets = (b64url) => new Uint8Array(Buffer.from(b64url, "base64url"));
const objet = (b64url) => JSON.parse(Buffer.from(b64url, "base64url").toString("utf8"));

/** Rend une fonction : jeton → « production », « preview », ou null si ce n'est pas le projet attendu. */
export function lecteurIdentite({ equipe = EQUIPE, projet = SITE } = {}) {
  const cles = new Map();
  let lues = -Infinity;

  async function cle(kid, fetchFn, maintenant) {
    // Clé inconnue : Vercel en a peut-être changé. Relues au plus une fois par minute, pour qu'un faux jeton ne serve pas
    // à inonder Vercel de demandes.
    if (!cles.has(kid) && maintenant - lues > RELIRE_CLES_S) {
      const r = await fetchFn(`${EMETTEUR}/.well-known/jwks`, { signal: AbortSignal.timeout(5000) });
      if (!r.ok) return null;
      lues = maintenant;
      for (const k of (await r.json()).keys || []) {
        if (k.kty !== "RSA" || typeof k.kid !== "string") continue;
        cles.set(k.kid, await crypto.subtle.importKey("jwk", { kty: k.kty, n: k.n, e: k.e }, { name: "RSASSA-PKCS1-v1_5", hash: "SHA-256" }, false, ["verify"]));
      }
    }
    return cles.get(kid) ?? null;
  }

  return async function reconnaitre(request, { fetchFn, maintenant }) {
    const parties = (request.headers.get("authorization") || "").replace(/^Bearer /, "").split(".");
    if (parties.length !== 3) return null;
    let tete, c;
    try { [tete, c] = [objet(parties[0]), objet(parties[1])]; } catch { return null; }
    if (tete?.alg !== "RS256" || typeof tete.kid !== "string") return null;
    try {
      const publique = await cle(tete.kid, fetchFn, maintenant);
      if (!publique || !(await crypto.subtle.verify("RSASSA-PKCS1-v1_5", publique, octets(parties[2]), new TextEncoder().encode(`${parties[0]}.${parties[1]}`)))) return null;
    } catch { return null; }
    const bon = [EMETTEUR, `${EMETTEUR}/${equipe.slug}`].includes(c.iss) && c.aud === `https://vercel.com/${equipe.slug}`
      && c.owner_id === equipe.id && c.project_id === projet && c.exp > maintenant && !(c.nbf > maintenant + 60);
    return bon && ["production", "preview"].includes(c.environment) ? c.environment : null;
  };
}

export const duSite = lecteurIdentite();
export const deLaPasserelle = lecteurIdentite({ projet: PASSERELLE });
