// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Clé PUBLIQUE du site pour la démonstration (ADR-0077) : à coller dans la variable
// URAG_DEMO_SITE_KEY du serveur de démonstration. Elle n'ouvre rien à elle seule.
import { cleSite } from "./_cle-site.js";

export async function GET() {
  try {
    const { publique } = await cleSite();
    return new Response(
      `URAG_DEMO_SITE_KEY=${publique}\n\nÀ coller dans les variables du serveur de démonstration (Altare), puis redéployer.\nCette clé est publique : elle permet seulement de vérifier les connexions signées par ce site.\n`,
      { headers: { "content-type": "text/plain; charset=utf-8", "cache-control": "no-store" } },
    );
  } catch (e) {
    console.error("demo-cle :", e.message);
    return new Response("Clé indisponible pour le moment.\n", { status: 503, headers: { "content-type": "text/plain; charset=utf-8" } });
  }
}
