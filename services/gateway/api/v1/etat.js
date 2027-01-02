// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
import { prevenir } from "../_lib/alertes.js";
import { rappelerCopie } from "../_lib/copie.js";
import { pressees } from "../_lib/demandes.js";
import { coffre } from "../_lib/coffre.js";
import { magasin } from "../_lib/magasin.js";
import { etat } from "../_lib/passerelle.js";

/** État public. Appelé aussi trois fois par jour par Vercel (vercel.json, « crons ») : le ménage efface ce qui a pris fin,
 *  et la base reste active, car Supabase met en pause un projet gratuit resté une semaine sans demandes. Au même moment,
 *  l'équipe est prévenue si une demande approche de ses 24 heures (ADR-0135), ou si la dernière copie de sécurité a plus de
 *  trente jours (ADR-0149). */
export async function GET(request) {
  if ((request.headers.get("user-agent") || "").startsWith("vercel-cron/")) {
    await magasin.menage().catch((e) => console.error("ménage :", e.message));
    const c = { fetchFn: fetch, maintenant: Math.floor(Date.now() / 1000) };
    await rappeler(process.env, magasin, c);
    await rappelerCopie(process.env, magasin, c);
  }
  return etat(process.env, magasin);
}

/** Un rappel au plus toutes les six heures, même si l'on appelle cette adresse en se faisant passer pour Vercel. */
export async function rappeler(env, store, c) {
  try {
    if (!(await pressees(coffre(store, env), c.maintenant))) return 0;
    if ((await store.ajouter("alertes/rappel", { fin: c.maintenant + 6 * 3600 })) > 1) return 0;
    return await prevenir(env, store, c);
  } catch (e) {
    console.error("rappel :", e.message);
    return 0;
  }
}
