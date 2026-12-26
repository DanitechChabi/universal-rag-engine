// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Porte d'entrée du stockage en ligne (ADR-0102). Aucune clé à créer ni à garder : Vercel signe l'identité de chaque
// fonction en ligne (jeton OIDC), et seule la production du site et de la passerelle est acceptée. Le projet lu dans
// le jeton choisit l'espace : le site ne peut pas lire la passerelle, ni l'inverse, quoi que dise la demande.
const EMETTEUR = "https://oidc.vercel.com";
const CORPS_MAX = 4_000_000;
const RELIRE_CLES_S = 60;

const octets = (b64url) => Uint8Array.from(atob(b64url.replace(/-/g, "+").replace(/_/g, "/")), (c) => c.charCodeAt(0));
const objet = (b64url) => JSON.parse(new TextDecoder().decode(octets(b64url)));
const json = (corps, statut = 200) =>
  new Response(JSON.stringify(corps), { status: statut, headers: { "content-type": "application/json; charset=utf-8", "cache-control": "no-store" } });

/**
 * equipe : { id, slug } ; projets : { <identifiant du projet Vercel>: <espace> } ;
 * executer(espace, operations) → réponses de rangement.traiter.
 */
export function creerService({ equipe, projets, executer, fetchFn = fetch, maintenant = () => Date.now() / 1000 }) {
  const cles = new Map();
  let lues = -Infinity;

  async function cle(kid) {
    // Clé inconnue : Vercel en a peut-être changé. Relues au plus une fois par minute, pour qu'un faux jeton ne serve pas
    // à inonder Vercel de demandes.
    if (!cles.has(kid) && maintenant() - lues > RELIRE_CLES_S) {
      const r = await fetchFn(`${EMETTEUR}/.well-known/jwks`);
      if (!r.ok) throw new Error(`clés de Vercel illisibles (${r.status})`);
      lues = maintenant();
      for (const k of (await r.json()).keys || []) {
        if (k.kty !== "RSA" || typeof k.kid !== "string") continue;
        cles.set(k.kid, await crypto.subtle.importKey("jwk", { kty: k.kty, n: k.n, e: k.e }, { name: "RSASSA-PKCS1-v1_5", hash: "SHA-256" }, false, ["verify"]));
      }
    }
    return cles.get(kid);
  }

  /** L'espace auquel ce jeton donne droit, ou null. */
  async function espaceDe(entete) {
    const parties = String(entete || "").replace(/^Bearer /, "").split(".");
    if (parties.length !== 3) return null;
    let tete, c, sceau;
    try {
      [tete, c, sceau] = [objet(parties[0]), objet(parties[1]), octets(parties[2])];
    } catch {
      return null;
    }
    if (tete?.alg !== "RS256" || typeof tete.kid !== "string") return null;
    const publique = await cle(tete.kid);
    if (!publique) return null;
    if (!(await crypto.subtle.verify("RSASSA-PKCS1-v1_5", publique, sceau, new TextEncoder().encode(`${parties[0]}.${parties[1]}`)))) return null;
    const t = maintenant();
    const bon = [EMETTEUR, `${EMETTEUR}/${equipe.slug}`].includes(c.iss) && c.aud === `https://vercel.com/${equipe.slug}`
      && c.owner_id === equipe.id && c.environment === "production" && c.exp > t && !(c.nbf > t + 60);
    return bon && Object.hasOwn(projets, c.project_id) ? projets[c.project_id] : null;
  }

  return async function repondre(request) {
    if (request.method !== "POST") return json({ code: "methode" }, 405);
    try {
      const espace = await espaceDe(request.headers.get("authorization"));
      if (!espace) return json({ code: "identite" }, 401);
      const brut = await request.text();
      if (brut.length > CORPS_MAX) return json({ code: "trop_lourd" }, 413);
      let operations;
      try {
        operations = JSON.parse(brut).operations;
      } catch { /* refus ci-dessous */ }
      if (!Array.isArray(operations) || !operations.length) return json({ code: "demande" }, 400);
      return json({ resultats: await executer(espace, operations) });
    } catch (e) {
      // Le détail reste dans le journal ; ni clé ni contenu n'y figurent (message de PostgreSQL seul).
      console.error("stockage :", e.code || "", e.message);
      return e.code === "22023" ? json({ code: "demande" }, 400) : json({ code: "indisponible" }, 503);
    }
  };
}
