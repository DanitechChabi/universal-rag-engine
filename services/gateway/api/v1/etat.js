// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
import { magasin } from "../_lib/magasin.js";
import { etat } from "../_lib/passerelle.js";

/** État public. Appelé aussi trois fois par jour par Vercel (vercel.json, « crons ») : le ménage efface ce qui a pris fin,
 *  et la base reste active, car Supabase met en pause un projet gratuit resté une semaine sans demandes. */
export async function GET(request) {
  if ((request.headers.get("user-agent") || "").startsWith("vercel-cron/")) {
    await magasin.menage().catch((e) => console.error("ménage :", e.message));
  }
  return etat(process.env, magasin);
}
