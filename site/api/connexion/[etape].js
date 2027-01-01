// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Relais de connexion en un clic (ADR-0096) : une seule fonction pour ses quatre adresses, car l'offre
// Vercel du site en accepte douze en tout. « /api/connexion » arrive ici par vercel.json (étape « services »).
import * as depart from "../_connexion-depart.js";
import * as jeton from "../_connexion-jeton.js";
import * as retour from "../_connexion-retour.js";
import * as services from "../_connexion-services.js";
import { json } from "../_connexion.js";

const ETAPES = new Map(Object.entries({ depart, jeton, retour, services }));

/** Étape demandée : dernier mot de l'adresse, ou réglage ajouté par la redirection interne de Vercel. */
function etape(request) {
  const url = new URL(request.url);
  const mot = url.pathname.split("/").filter(Boolean).pop();
  return ETAPES.get(mot === "connexion" ? "services" : mot) || ETAPES.get(url.searchParams.get("etape"));
}

function repondre(methode) {
  return (request) => {
    const e = etape(request);
    if (!e) return json({ erreur: "demande" }, 404);
    return e[methode] ? e[methode](request) : json({ erreur: "demande" }, 405);
  };
}

export const GET = repondre("GET");
export const POST = repondre("POST");
