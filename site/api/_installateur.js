// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Installateur Windows : publié dans un dépôt GitHub public, sans le code de Ragoria (ADR-0102). GitHub ne limite pas ces
// téléchargements. Chaque version y dépose « version.json » ; l'adresse « latest » mène toujours à la dernière.
const DEPOT = process.env.RAGORIA_DEPOT_TELECHARGEMENTS || "DanitechChabi/ragoria-telechargements";
const DERNIERE = `https://github.com/${DEPOT}/releases/latest/download/version.json`;
const RELIRE_MS = 300_000;

let gardee = null; // { quand, version }

const valable = (v) => v && /^\d{1,4}\.\d{1,4}\.\d{1,4}$/.test(v.version || "") && Number.isInteger(v.taille) && v.taille > 1e6 && /^[0-9a-f]{64}$/.test(v.sha256 || "");

/** { version, taille, sha256, date } de l'installateur proposé, null si aucun n'est publié. */
export async function derniere() {
  if (gardee && Date.now() - gardee.quand < RELIRE_MS) return gardee.version;
  let version;
  try {
    const r = await fetch(DERNIERE, { signal: AbortSignal.timeout(6_000) });
    if (!r.ok && r.status !== 404) throw new Error(`GitHub répond ${r.status}`);
    version = r.ok ? await r.json() : null;
    if (version && !valable(version)) throw new Error("version.json illisible");
  } catch (e) {
    if (gardee?.version) return gardee.version; // GitHub ne répond pas : la version connue reste la bonne
    throw e;
  }
  if (version) gardee = { quand: Date.now(), version };
  return version;
}

export const lien = ({ version }) => `https://github.com/${DEPOT}/releases/download/v${version}/Ragoria_${version}_x64-setup.exe`;

/** Pour les essais. */
export const oublier = () => { gardee = null; };
