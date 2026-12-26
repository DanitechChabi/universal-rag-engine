// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Services que Ragoria peut relier en un clic aujourd'hui (ADR-0096). Lu par chaque installation : un service
// déclaré ici fait apparaître son bouton partout, sans mise à jour.
import { disponibles, json, SERVICES } from "./_connexion.js";

export function GET() {
  return json({ version: 1, services: disponibles().map((id) => ({ id, nom: SERVICES[id].nom })) }, 200, { "cache-control": "public, max-age=60, s-maxage=60" });
}
