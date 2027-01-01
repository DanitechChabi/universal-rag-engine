// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
import { magasin } from "../_lib/magasin.js";
import { rechercher } from "../_lib/passerelle.js";

export const maxDuration = 30;

export function POST(request) {
  return rechercher(request, { env: process.env, store: magasin, fetchFn: fetch, maintenant: Math.floor(Date.now() / 1000) });
}
