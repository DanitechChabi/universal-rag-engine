// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Export CSV des personnes qui ont téléchargé Ragoria. Fermé tant que PROSPECTS_PASSWORD n'est pas
// défini dans les réglages Vercel du projet ; protégé par l'authentification du navigateur
// (identifiant « admin », mot de passe = PROSPECTS_PASSWORD).
import { reprendreProspects } from "./_ancien.js";
import { lister } from "./_rangement.js";

const COLONNES = ["date", "nom", "email", "organisation", "profil", "pays", "usage", "nouvelles", "version",
  "pays_detecte", "ville_detectee", "navigateur", "demande", "compte", "acces_a_ouvrir", "id"];

function egal(a, b) {
  const x = new TextEncoder().encode(a), y = new TextEncoder().encode(b);
  let d = x.length ^ y.length;
  for (let i = 0; i < Math.max(x.length, y.length); i++) d |= (x[i] || 0) ^ (y[i] || 0);
  return d === 0;
}

function cellule(v) {
  let s = v === undefined || v === null ? "" : String(v);
  if (/^[=+\-@\t\r]/.test(s)) s = "'" + s; // pas de formule exécutée à l'ouverture dans un tableur
  return /[;"\n\r]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
}

export async function GET(request) {
  const secret = process.env.PROSPECTS_PASSWORD;
  if (!secret || secret.length < 12) return new Response("Introuvable", { status: 404 });
  const auth = request.headers.get("authorization") || "";
  const [type, valeur] = auth.split(" ");
  let mdp = "";
  try {
    mdp = type === "Basic" ? atob(valeur || "").split(":").slice(1).join(":") : "";
  } catch { /* en-tête mal formé */ }
  if (!egal(mdp, secret)) {
    return new Response("Accès réservé", { status: 401, headers: { "www-authenticate": 'Basic realm="Prospects Ragoria", charset="UTF-8"' } });
  }
  // Fiches d'avant le 22 décembre 2026 : recopiées dès que Vercel rouvre l'ancien espace ; d'ici là, le
  // nom du fichier dit qu'elles manquent.
  const reprises = await reprendreProspects().catch((e) => (console.error("prospects, reprise :", e.message), null));
  let lignes;
  try {
    lignes = (await lister("prospects/")).map((f) => f.valeur);
  } catch (e) {
    console.error("prospects, stockage :", e.message);
    return new Response("Le stockage ne répond pas. Réessayez dans un instant.", { status: 503, headers: { "content-type": "text/plain; charset=utf-8" } });
  }
  lignes.sort((a, b) => String(b.date).localeCompare(String(a.date)));
  const csv = "﻿" + [COLONNES.join(";"), ...lignes.map((l) => COLONNES.map((c) => cellule(l[c])).join(";"))].join("\r\n");
  return new Response(csv, {
    headers: {
      "content-type": "text/csv; charset=utf-8",
      "content-disposition": `attachment; filename="prospects-ragoria-${new Date().toISOString().slice(0, 10)}${reprises === null ? "-sans-les-fiches-anciennes" : ""}.csv"`,
      "cache-control": "no-store",
    },
  });
}
