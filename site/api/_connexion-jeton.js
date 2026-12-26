// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Échange de serveur à serveur (ADR-0096) : billet + secret de l'installation contre un jeton, ou jeton de
// rafraîchissement contre un nouveau jeton d'accès. Rien n'est gardé ni écrit dans un journal.
import { echanger, json, rafraichir } from "./_connexion.js";

export async function POST(request) {
  const texte = await request.text();
  if (texte.length > 20_000) return json({ erreur: "demande" }, 413);
  let c;
  try {
    c = JSON.parse(texte);
  } catch {
    return json({ erreur: "demande" }, 400);
  }
  if (!c || typeof c !== "object") return json({ erreur: "demande" }, 400);
  try {
    const r = c.billet ? await echanger(c.billet, c.verificateur) : await rafraichir(String(c.service || ""), c.refresh_token);
    return json(r.corps, r.statut);
  } catch (e) {
    console.error("connexion/jeton :", e.message);
    return json({ erreur: "injoignable" }, 503);
  }
}

export const GET = () => json({ erreur: "demande" }, 405, { allow: "POST" });
