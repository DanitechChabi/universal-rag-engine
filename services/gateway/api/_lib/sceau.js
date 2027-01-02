// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Une copie de sécurité ne circule que scellée (ADR-0149) : compressée, puis chiffrée (AES-256-GCM) avec une clé tirée de la
// phrase secrète (PBKDF2, 600 000 tours). Le navigateur sait l'ouvrir seul, sans serveur (equipe/copie.js).
// Ce fichier existe en deux exemplaires identiques (site/api/_sceau.js et services/gateway/api/_lib/sceau.js), car Vercel
// publie chaque dossier séparément ; services/stockage/tests/copies.test.mjs vérifie qu'ils le restent.
import { createCipheriv, createDecipheriv, pbkdf2, randomBytes } from "node:crypto";
import { promisify } from "node:util";
import { gunzipSync, gzipSync } from "node:zlib";

const deriver = promisify(pbkdf2), TOURS = 600_000, MAX = 64_000_000;
const lisible = (b) => b.toString("base64url"), brut = (t) => Buffer.from(String(t ?? ""), "base64url");

/** Accents, majuscules et séparateurs ne comptent pas : une phrase recopiée d'un papier reste la même. */
export const normale = (phrase) =>
  String(phrase ?? "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();

const cle = (phrase, sel, tours) => deriver(normale(phrase), sel, tours, 32, "sha256");

/** De quoi reconnaître la phrase la fois suivante, sans la garder. */
export async function marque(phrase, sel = lisible(randomBytes(16))) {
  return { sel, marque: lisible(await cle(phrase, brut(sel), TOURS)) };
}

export async function sceller(contenu, phrase) {
  const sel = randomBytes(16), iv = randomBytes(12), c = createCipheriv("aes-256-gcm", await cle(phrase, sel, TOURS), iv);
  const corps = Buffer.concat([c.update(gzipSync(JSON.stringify(contenu))), c.final(), c.getAuthTag()]);
  return { tours: TOURS, sel: lisible(sel), iv: lisible(iv), contenu: lisible(corps) };
}

/** Ce que contient la copie ; null si la phrase n'est pas la bonne, ou si le fichier a été touché. */
export async function ouvrir(partie, phrase) {
  try {
    const corps = brut(partie.contenu), fin = corps.length - 16;
    if (fin < 1 || !(partie.tours >= 100_000 && partie.tours <= 2_000_000)) return null;
    const d = createDecipheriv("aes-256-gcm", await cle(phrase, brut(partie.sel), partie.tours), brut(partie.iv));
    d.setAuthTag(corps.subarray(fin));
    return JSON.parse(gunzipSync(Buffer.concat([d.update(corps.subarray(0, fin)), d.final()]), { maxOutputLength: MAX }).toString("utf8"));
  } catch {
    return null;
  }
}
