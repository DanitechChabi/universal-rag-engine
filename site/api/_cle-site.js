// Clé de signature du site pour la démonstration (ADR-0077). Tirée au hasard par le site lui-même à
// la première demande et gardée dans l'espace privé Vercel Blob : la clé privée ne passe jamais par
// une personne, un message ou Git. Seule la clé publique est montrée (/api/demo-cle), pour la
// variable URAG_DEMO_SITE_KEY du serveur de démonstration.
import crypto from "node:crypto";
import { listPage, putPrivate, readPrivateJson } from "./_blob.js";

const CHEMIN = "demo/cle-site.json";

async function lire() {
  const b = (await listPage(CHEMIN)).blobs?.find((x) => x.pathname === CHEMIN);
  return b ? readPrivateJson(b.url) : null;
}

/** { prive: KeyObject, publique: base64 des 32 octets } */
export async function cleSite() {
  let fiche = await lire();
  if (!fiche) {
    const { privateKey, publicKey } = crypto.generateKeyPairSync("ed25519");
    const nouvelle = {
      prive: privateKey.export({ type: "pkcs8", format: "pem" }),
      publique: publicKey.export({ type: "spki", format: "der" }).subarray(-32).toString("base64"),
      date: new Date().toISOString(),
    };
    try {
      await putPrivate(CHEMIN, JSON.stringify(nouvelle)); // sans remplacement : une seule clé, même en concurrence
      fiche = nouvelle;
    } catch {
      fiche = await lire(); // une autre demande l'a créée au même instant
      if (!fiche) throw new Error("clé du site impossible à enregistrer");
    }
  }
  return { prive: crypto.createPrivateKey(fiche.prive), publique: fiche.publique };
}

/** Corps de connexion signé pour POST /api/v1/auth/site-demo (même message que le serveur). */
export function signer(prive, login) {
  const ts = Math.floor(Date.now() / 1000);
  const nonce = crypto.randomBytes(18).toString("base64url");
  const message = Buffer.from(`ragoria-site-demo\n${login}\n${ts}\n${nonce}`);
  return { login, ts, nonce, signature: crypto.sign(null, message, prive).toString("base64") };
}
