// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Lien court https://ragoria.vercel.app/demo : renvoie vers la démonstration en ligne (essai Codespaces,
// puis serveur), dont l'adresse n'est écrite nulle part dans le code : réglage RAGORIA_DEMO_URL du
// projet Vercel. Si la démonstration est arrêtée, le visiteur voit une page claire au lieu d'une erreur.

const CONTACT = "read.archicorp@gmail.com";

function page(titre, texte, statut) {
  const html = `<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>${titre} — Ragoria</title>
<meta name="robots" content="noindex"><link rel="icon" href="/logo.svg">
<style>
:root{--ink:#0f0f11;--text-2:#4c4d54;--bg:#fff;--line:#e4e4e8}
@media (prefers-color-scheme:dark){:root{--ink:#f4f4f5;--text-2:#b4b5bc;--bg:#0b0b0c;--line:#2c2c31}}
body{margin:0;min-height:100vh;display:grid;place-items:center;background:var(--bg);color:var(--ink);
font:16px/1.6 Inter,system-ui,sans-serif;padding:24px 16px;box-sizing:border-box}
main{max-width:520px;text-align:center}
img{height:44px;margin-bottom:28px}
h1{font-size:26px;line-height:1.25;margin:0 0 12px}
p{color:var(--text-2);margin:0 0 24px}
a.btn{display:inline-block;padding:11px 20px;border-radius:999px;border:1px solid var(--line);color:var(--ink);
text-decoration:none;font-weight:600;margin:4px}
a.btn.main{background:var(--ink);border-color:var(--ink);color:var(--bg)}
</style></head><body><main>
<picture><source srcset="/wordmark.svg" media="(prefers-color-scheme: dark)"><img src="/wordmark-encre.svg" alt="Ragoria"></picture>
<h1>${titre}</h1><p>${texte}</p>
<a class="btn main" href="mailto:${CONTACT}?subject=D%C3%A9monstration%20Ragoria">Demander une démonstration</a>
<a class="btn" href="/">Découvrir Ragoria</a>
</main></body></html>`;
  return new Response(html, {
    status: statut,
    headers: { "content-type": "text/html; charset=utf-8", "cache-control": "no-store" },
  });
}

/** Adresse https de la démonstration, ou null si le réglage est absent ou invalide. */
export function adresseDemo(valeur) {
  try {
    const u = new URL(String(valeur || "").trim());
    return u.protocol === "https:" ? u.origin : null;
  } catch {
    return null;
  }
}

export async function GET() {
  const cible = adresseDemo(process.env.RAGORIA_DEMO_URL);
  if (!cible) {
    return page("Démonstration bientôt en ligne", "La démonstration en ligne n’est pas encore ouverte.", 503);
  }
  // Démonstration allumée et publique ? (point de santé de l'API, sans compte)
  try {
    const r = await fetch(`${cible}/api/v1/admin/health`, {
      redirect: "manual",
      signal: AbortSignal.timeout(6000),
    });
    if (r.status === 200) {
      return new Response(null, { status: 302, headers: { location: `${cible}/`, "cache-control": "no-store" } });
    }
  } catch {
    // arrêtée, injoignable ou trop lente : même réponse
  }
  return page(
    "Démonstration arrêtée pour le moment",
    "La démonstration en ligne de Ragoria n’est pas allumée en ce moment. Écrivez-nous : nous l’ouvrons pour vous.",
    503,
  );
}
