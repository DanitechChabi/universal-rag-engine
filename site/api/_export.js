// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Exports réservés au porteur du projet (fiches des visiteurs, avis) : fermés tant que PROSPECTS_PASSWORD n'est pas défini
// dans les réglages Vercel, puis protégés par l'authentification du navigateur (identifiant « admin »).

function egal(a, b) {
  const x = new TextEncoder().encode(a), y = new TextEncoder().encode(b);
  let d = x.length ^ y.length;
  for (let i = 0; i < Math.max(x.length, y.length); i++) d |= (x[i] || 0) ^ (y[i] || 0);
  return d === 0;
}

/** Réponse à renvoyer si l'accès est refusé, sinon null. */
export function refus(request) {
  const secret = process.env.PROSPECTS_PASSWORD;
  if (!secret || secret.length < 12) return new Response("Introuvable", { status: 404 });
  const auth = request.headers.get("authorization") || "";
  const [type, valeur] = auth.split(" ");
  let mdp = "";
  try {
    mdp = type === "Basic" ? atob(valeur || "").split(":").slice(1).join(":") : "";
  } catch { /* en-tête mal formé */ }
  if (egal(mdp, secret)) return null;
  return new Response("Accès réservé", { status: 401, headers: { "www-authenticate": 'Basic realm="Prospects Ragoria", charset="UTF-8"' } });
}

function cellule(v) {
  let s = v === undefined || v === null ? "" : String(v);
  if (/^[=+\-@\t\r]/.test(s)) s = "'" + s; // pas de formule exécutée à l'ouverture dans un tableur
  return /[;"\n\r]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
}

/** Un tableau lu par Excel et LibreOffice, les plus récentes d'abord. */
export function tableur(nom, colonnes, lignes) {
  lignes.sort((a, b) => String(b.date).localeCompare(String(a.date)));
  const csv = "\ufeff" + [colonnes.join(";"), ...lignes.map((l) => colonnes.map((c) => cellule(l[c])).join(";"))].join("\r\n");
  return new Response(csv, {
    headers: {
      "content-type": "text/csv; charset=utf-8",
      "content-disposition": `attachment; filename="${nom}.csv"`,
      "cache-control": "no-store",
    },
  });
}

export const enPanne = () => new Response("Le stockage ne répond pas. Réessayez dans un instant.", { status: 503, headers: { "content-type": "text/plain; charset=utf-8" } });
