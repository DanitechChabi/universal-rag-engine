// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Clé de signature du site pour la démonstration (ADR-0077). Tirée au hasard par le site lui-même à
// la première demande et gardée dans son stockage privé : la clé privée ne passe jamais par
// une personne, un message ou Git. Seule la clé publique est montrée (/api/demo-cle), pour la
// variable URAG_DEMO_SITE_KEY du serveur de démonstration.
import crypto from "node:crypto";
import { uneFois } from "./_rangement.js";

const CHEMIN = "demo/cle-site";

/** { prive: KeyObject, publique: base64 des 32 octets } */
export async function cleSite() {
  const fiche = await uneFois(CHEMIN, () => {
    const { privateKey, publicKey } = crypto.generateKeyPairSync("ed25519");
    return {
      prive: privateKey.export({ type: "pkcs8", format: "pem" }),
      publique: publicKey.export({ type: "spki", format: "der" }).subarray(-32).toString("base64"),
    };
  });
  return { prive: crypto.createPrivateKey(fiche.prive), publique: fiche.publique };
}

/** Corps de connexion signé pour POST /api/v1/auth/site-demo (même message que le serveur). */
export function signer(prive, login) {
  const ts = Math.floor(Date.now() / 1000);
  const nonce = crypto.randomBytes(18).toString("base64url");
  const message = Buffer.from(`ragoria-site-demo\n${login}\n${ts}\n${nonce}`);
  return { login, ts, nonce, signature: crypto.sign(null, message, prive).toString("base64") };
}
