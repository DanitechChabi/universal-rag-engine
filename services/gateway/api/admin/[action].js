// Page d'administration : une seule fonction pour toutes ses actions (/api/admin/session, /fournisseurs, /recherche,
// /tester, /partages). L'offre gratuite de Vercel en accepte douze par projet.
import { connexion, deconnexion, enregistrer, lister, recherche, retirerPartage, tester } from "../_lib/admin.js";
import { blobStore } from "../_lib/compteurs.js";
import { erreurOpenAI } from "../_lib/passerelle.js";

export const ACTIONS = {
  session: { POST: connexion, DELETE: () => deconnexion() },
  fournisseurs: { GET: lister, PUT: enregistrer },
  recherche: { GET: recherche, PUT: recherche, POST: recherche },
  tester: { POST: tester },
  partages: { POST: retirerPartage },
};

function repondre(request) {
  const action = new URL(request.url, "https://x").pathname.split("/").filter(Boolean).pop() || "";
  const faire = Object.hasOwn(ACTIONS, action) ? ACTIONS[action][request.method] : undefined;
  if (!faire) return erreurOpenAI(404, "Action inconnue.", "inconnu");
  return faire(request, { env: process.env, store: blobStore, maintenant: Math.floor(Date.now() / 1000), fetchFn: fetch });
}

export { repondre as DELETE, repondre as GET, repondre as POST, repondre as PUT };
