// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Service client : une seule fonction pour /v1/aide/question, /demande, /suivre et /poste (douze au plus par projet).
import { aider } from "../../_lib/aide.js";
import { magasin } from "../../_lib/magasin.js";

export function POST(request) {
  return aider(request, { env: process.env, store: magasin, fetchFn: fetch, maintenant: Math.floor(Date.now() / 1000) });
}
