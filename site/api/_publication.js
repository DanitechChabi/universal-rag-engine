// Publication de l'installateur Windows (ADR-0098). GitHub le construit, l'essaie comme un client, puis
// l'envoie ici en prouvant son identité par un jeton signé par GitHub (OIDC) : aucun secret à créer ni à
// garder. Le fichier reste privé ; chaque téléchargement reçoit une adresse signée d'une heure.
import crypto from "node:crypto";
import { jetonEnvoi, lienSigne, lirePrive, listPage, putPrivate, supprimer } from "./_blob.js";

const EMETTEUR = "https://token.actions.githubusercontent.com";
const PUBLIC = "https://ragoria.vercel.app";
const DEPOT = "DanitechChabi/universal-rag-engine";
const TRAVAIL = `${DEPOT}/.github/workflows/desktop.yml@`;
const BRANCHES = new Set(["refs/heads/claude/phase-9-assistant", "refs/heads/main"]);
const DERNIERE = "windows/derniere.json";
const VERSION = /^\d{1,4}\.\d{1,4}\.\d{1,4}$/;
const TAILLE_MAX = 600e6;
// Offre gratuite de Vercel : 10 Go envoyés par mois ; au-delà, tout le stockage est coupé trente jours
// (formulaires et licences compris). On s'arrête avant.
const OCTETS_MOIS = 8e9;

const chemin = (version) => `windows/Ragoria_${version}_x64-setup.exe`;

/** 1 si a > b, -1 si a < b, 0 si égales. */
export function comparer(a, b) {
  const x = a.split(".").map(Number), y = b.split(".").map(Number);
  for (let i = 0; i < 3; i++) if (x[i] !== y[i]) return x[i] > y[i] ? 1 : -1;
  return 0;
}

/** Le jeton vient-il bien de la fabrication de l'installateur, dans notre dépôt ? */
export async function jetonGithub(entete, maintenant = Date.now() / 1000) {
  const parties = String(entete || "").replace(/^Bearer /, "").split(".");
  if (parties.length !== 3) return false;
  let tete, c;
  try {
    [tete, c] = parties.slice(0, 2).map((p) => JSON.parse(Buffer.from(p, "base64url").toString("utf8")));
  } catch {
    return false;
  }
  if (tete?.alg !== "RS256" || typeof tete.kid !== "string") return false;
  const r = await fetch(`${EMETTEUR}/.well-known/jwks`);
  if (!r.ok) throw new Error(`clés de GitHub illisibles (${r.status})`);
  const jwk = ((await r.json()).keys || []).find((k) => k.kid === tete.kid && k.kty === "RSA");
  if (!jwk) return false;
  const cle = crypto.createPublicKey({ key: jwk, format: "jwk" });
  if (!crypto.verify("RSA-SHA256", Buffer.from(`${parties[0]}.${parties[1]}`), cle, Buffer.from(parties[2], "base64url"))) return false;
  return c.iss === EMETTEUR && c.aud === PUBLIC && c.exp > maintenant && !(c.nbf > maintenant + 60)
    && c.repository === DEPOT && BRANCHES.has(c.ref) && String(c.workflow_ref || "").startsWith(TRAVAIL)
    && ["push", "workflow_dispatch"].includes(c.event_name);
}

/** { version, taille, sha256, date } de l'installateur proposé, ou null. */
export const derniere = () => lirePrive(DERNIERE);

/** Étape 1 : une place réservée à ce seul fichier. Une version déjà publiée ne se remplace pas. */
export async function ouvrir({ version, taille }) {
  if (!VERSION.test(version || "") || !Number.isInteger(taille) || taille < 1e6 || taille > TAILLE_MAX) return { statut: 400, corps: { message: "Demande incomplète." } };
  const d = await derniere();
  if (d && comparer(version, d.version) <= 0) return { statut: 409, corps: { message: `La version ${d.version} est déjà publiée.`, version: d.version } };
  // Une seule ancienne version gardée (celle proposée en ce moment) : l'espace est compté.
  const garde = new Set([DERNIERE, ...(d ? [chemin(d.version)] : [])]);
  await supprimer(((await listPage("windows/")).blobs || []).filter((b) => !garde.has(b.pathname)).map((b) => b.url));
  return { statut: 200, corps: { chemin: chemin(version), jeton: jetonEnvoi(chemin(version), taille, 3600) } };
}

/** Étape 2 : le fichier est arrivé en entier, le site le propose. */
export async function annoncer({ version, taille, sha256 }) {
  if (!VERSION.test(version || "") || !/^[0-9a-f]{64}$/.test(sha256 || "")) return { statut: 400, corps: { message: "Demande incomplète." } };
  const d = await derniere();
  if (d && comparer(version, d.version) < 0) return { statut: 409, corps: { message: `La version ${d.version} est déjà publiée.` } };
  const recu = ((await listPage(chemin(version))).blobs || []).find((b) => b.pathname === chemin(version));
  if (!recu || recu.size !== taille) return { statut: 422, corps: { message: "Le fichier reçu n'est pas complet." } };
  const lien = await lienSigne(chemin(version), 600);
  await putPrivate(DERNIERE, JSON.stringify({ version, taille, sha256, date: new Date().toISOString().slice(0, 10) }), "application/json", { remplacer: true });
  return { statut: 200, corps: { version, lien } };
}

/** Adresse d'une heure vers l'installateur ; null une fois le plafond du mois atteint. */
export async function lienInstallateur(d, maintenant = new Date()) {
  const mois = maintenant.toISOString().slice(0, 7);
  const deja = ((await listPage(`telechargements/${mois}-`)).blobs || []).filter((b) => b.pathname.includes("/windows-")).length;
  if ((deja + 1) * d.taille > OCTETS_MOIS) return null;
  return lienSigne(chemin(d.version), 3600);
}
