// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// La vraie passerelle, en mémoire, sur un port de cet ordinateur : l'application parle à son vrai code (ADR-0136).
// Les routes « /_… » tiennent lieu de la page de l'équipe. Le port est écrit sur la sortie ; la fermeture de l'entrée arrête tout.
import { createServer } from "node:http";
import { aider } from "../../services/gateway/api/_lib/aide.js";
import { coffre } from "../../services/gateway/api/_lib/coffre.js";
import { lister, traiterDemande } from "../../services/gateway/api/_lib/demandes.js";
import { inscrireEssai } from "../../services/gateway/api/_lib/passerelle.js";
import { listerPostes, traiterPoste } from "../../services/gateway/api/_lib/postes.js";
import { memoire } from "../../services/gateway/tests/memoire.js";

const env = { PASSERELLE_SECRET: "x".repeat(40), ARCHIVEXA_CLE_BOUTIQUE: process.env.CLE || "", INSCRIPTIONS_PAR_IP_PAR_JOUR: "1000", PASSERELLE_FOURNISSEURS: "[]" };
const store = memoire({ maintenant: () => maintenant() });
const recus = []; // ce que l'application a vraiment envoyé
let avance = 0, panne = false;
const maintenant = () => Math.floor(Date.now() / 1000) + avance;
const json = (x) => new Response(JSON.stringify(x), { headers: { "content-type": "application/json" } });

async function repondre(chemin, requete, corps) {
  const secret = coffre(store, env);
  if (chemin === "/_postes") return json(await listerPostes(secret, maintenant()));
  if (chemin === "/_poste") return json(await traiterPoste(secret, corps, maintenant()));
  if (chemin === "/_demandes") return json(await lister(secret, maintenant()));
  if (chemin === "/_demande") return json(await traiterDemande(secret, corps, maintenant()));
  if (chemin === "/_recus") return json(recus);
  if (chemin === "/_regler") { avance = corps.avance ?? avance; panne = corps.panne ?? panne; return json({}); }
  if (panne) return new Response("panne", { status: 502 });
  if (chemin === "/v1/essai") return inscrireEssai(requete, { env, store, maintenant: maintenant() });
  recus.push({ chemin, corps, installation: requete.headers.get("x-ragoria-installation"), jeton: (requete.headers.get("authorization") || "").slice(7).split(".")[0] });
  return aider(requete, { env, store, fetchFn: fetch, maintenant: maintenant(), duSite: async () => null });
}

const serveur = createServer(async (q, r) => {
  const morceaux = [];
  for await (const m of q) morceaux.push(m);
  const brut = Buffer.concat(morceaux), headers = new Headers(q.headers);
  const requete = new Request(`http://passerelle${q.url}`, { method: q.method, headers, ...(brut.length ? { body: brut } : {}) });
  let rep;
  try { rep = await repondre(q.url, requete, brut.length ? JSON.parse(brut) : {}); } catch (e) { rep = new Response(JSON.stringify({ message: String(e) }), { status: 500 }); }
  r.writeHead(rep.status, Object.fromEntries(rep.headers));
  r.end(Buffer.from(await rep.arrayBuffer()));
});
serveur.listen(0, "127.0.0.1", () => process.stdout.write(`${serveur.address().port}\n`));
process.stdin.on("end", () => process.exit(0)).resume();
