// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
import { modeles } from "../_lib/passerelle.js";

export function GET(request) {
  return modeles(request, { env: process.env, maintenant: Math.floor(Date.now() / 1000) });
}
