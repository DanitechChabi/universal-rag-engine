// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Page d'administration : une seule fonction pour toutes ses actions (/api/admin/session, /fournisseurs, /recherche,
// /tester, /partages, /stockage, et pour l'équipe : /demandes, /postes, /alertes, /copie). Douze fonctions au plus par projet.
import { connexion, deconnexion, enregistrer, lister, recherche, retirerPartage, stockage, tester } from "../_lib/admin.js";
import { copie } from "../_lib/copie.js";
import { alertes, demandes, postes } from "../_lib/equipe.js";
import { magasin } from "../_lib/magasin.js";
import { erreurOpenAI } from "../_lib/passerelle.js";

export const ACTIONS = {
  session: { POST: connexion, DELETE: () => deconnexion() },
  fournisseurs: { GET: lister, PUT: enregistrer },
  recherche: { GET: recherche, PUT: recherche, POST: recherche },
  tester: { POST: tester },
  partages: { POST: retirerPartage },
  stockage: { GET: stockage },
  demandes: { GET: demandes, POST: demandes },
  postes: { GET: postes, POST: postes },
  alertes: { GET: alertes, POST: alertes },
  copie: { GET: copie, POST: copie },
};

function repondre(request) {
  const action = new URL(request.url, "https://x").pathname.split("/").filter(Boolean).pop() || "";
  const faire = Object.hasOwn(ACTIONS, action) ? ACTIONS[action][request.method] : undefined;
  if (!faire) return erreurOpenAI(404, "Action inconnue.", "inconnu");
  return faire(request, { env: process.env, store: magasin, maintenant: Math.floor(Date.now() / 1000), fetchFn: fetch });
}

export { repondre as DELETE, repondre as GET, repondre as POST, repondre as PUT };
