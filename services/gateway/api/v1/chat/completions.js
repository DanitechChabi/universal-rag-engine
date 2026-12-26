// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
import { magasin } from "../../_lib/magasin.js";
import { completer } from "../../_lib/passerelle.js";

export const maxDuration = 300; // réponses au fil de l'eau ; un long fichier de code peut demander plusieurs minutes

export function POST(request) {
  return completer(request, { env: process.env, store: magasin, fetchFn: fetch, maintenant: Math.floor(Date.now() / 1000) });
}
