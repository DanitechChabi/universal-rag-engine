// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
import { magasin } from "../_lib/magasin.js";
import { inscrireEssai } from "../_lib/passerelle.js";

export function POST(request) {
  return inscrireEssai(request, { env: process.env, store: magasin, maintenant: Math.floor(Date.now() / 1000) });
}
