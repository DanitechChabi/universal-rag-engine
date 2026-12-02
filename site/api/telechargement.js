// Formulaire de téléchargement : enregistre le profil dans un espace privé (Vercel Blob « ragoria-prospects »)
// puis remet l'adresse de l'installateur, qui n'est publiée nulle part ailleurs.
import { head, put } from "@vercel/blob";
import { json, valider } from "./_prospects.js";

const ID = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;

function contexte(request) {
  const h = request.headers;
  return {
    date: new Date().toISOString(),
    version: process.env.RAGORIA_DOWNLOAD_VERSION || "",
    pays_detecte: h.get("x-vercel-ip-country") || "",
    ville_detectee: decodeURIComponent(h.get("x-vercel-ip-city") || ""),
    navigateur: (h.get("user-agent") || "").slice(0, 300),
  };
}

export async function POST(request) {
  const url = process.env.RAGORIA_DOWNLOAD_URL;
  if (!url) return json({ message: "Téléchargement momentanément indisponible." }, 503);
  let corps;
  try {
    corps = await request.json();
  } catch {
    return json({ message: "Requête invalide." }, 400);
  }

  // Visiteur déjà enregistré sur ce navigateur : on trace le nouveau téléchargement, sans redemander.
  if (corps && typeof corps.retour_id === "string") {
    if (!ID.test(corps.retour_id)) return json({ message: "Requête invalide." }, 400);
    try {
      await head(`prospects/${corps.retour_id}.json`);
    } catch {
      return json({ message: "Merci de remplir à nouveau le formulaire.", formulaire: true }, 404);
    }
    await put(`telechargements/${new Date().toISOString().slice(0, 10)}/${crypto.randomUUID()}.json`,
      JSON.stringify({ prospect: corps.retour_id, ...contexte(request) }), { access: "private", contentType: "application/json" });
    return json({ url, version: process.env.RAGORIA_DOWNLOAD_VERSION || "" });
  }

  const v = valider(corps);
  if (!v.ok) return json({ message: v.message, champ: v.champ }, 400);
  const id = crypto.randomUUID();
  await put(`prospects/${id}.json`, JSON.stringify({ id, ...v.valeur, ...contexte(request) }, null, 1),
    { access: "private", contentType: "application/json" });
  return json({ id, url, version: process.env.RAGORIA_DOWNLOAD_VERSION || "" });
}

export function GET() {
  return json({ message: "Utilisez le formulaire du site." }, 405, { allow: "POST" });
}
