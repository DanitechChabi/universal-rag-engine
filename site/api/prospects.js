// Export CSV des personnes qui ont téléchargé Ragoria. Fermé tant que PROSPECTS_PASSWORD n'est pas
// défini dans les réglages Vercel du projet ; protégé par l'authentification du navigateur
// (identifiant « admin », mot de passe = PROSPECTS_PASSWORD).
import { get, list } from "@vercel/blob";

const COLONNES = ["date", "nom", "email", "organisation", "profil", "pays", "usage", "nouvelles", "version",
  "pays_detecte", "ville_detectee", "navigateur", "id"];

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

async function lire(pathname) {
  const r = await get(pathname, { access: "private" });
  if (!r || r.statusCode !== 200) return null;
  return JSON.parse(await new Response(r.stream).text());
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
  const lignes = [];
  let curseur;
  do {
    const page = await list({ prefix: "prospects/", cursor: curseur, limit: 1000 });
    for (const b of page.blobs) {
      const p = await lire(b.pathname);
      if (p) lignes.push(p);
    }
    curseur = page.hasMore ? page.cursor : undefined;
  } while (curseur);
  lignes.sort((a, b) => String(b.date).localeCompare(String(a.date)));
  const csv = "﻿" + [COLONNES.join(";"), ...lignes.map((l) => COLONNES.map((c) => cellule(l[c])).join(";"))].join("\r\n");
  return new Response(csv, {
    headers: {
      "content-type": "text/csv; charset=utf-8",
      "content-disposition": `attachment; filename="prospects-ragoria-${new Date().toISOString().slice(0, 10)}.csv"`,
      "cache-control": "no-store",
    },
  });
}
