// Lien court https://ragoria.vercel.app/demo : renvoie vers la démonstration en ligne. On essaie d'abord
// le réglage RAGORIA_DEMO_URL du projet Vercel, puis le relais public de la démonstration hébergée
// (ADR-0053), pour que le bouton marche même si le réglage pointe vers un ancien serveur.
// Si aucune n'est allumée, le visiteur voit une page claire au lieu d'une erreur.

const CONTACT = "read.archicorp@gmail.com";

function page(titre, texte, statut) {
  const html = `<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>${titre} — Ragoria</title>
<meta name="robots" content="noindex"><link rel="icon" href="/logo.svg">
<style>
:root{--ink:#141414;--text-2:#57554f;--bg:#fafaf8;--gold:#b08a2e;--line:#e8e6e1}
@media (prefers-color-scheme:dark){:root{--ink:#f3f2ee;--text-2:#b4b1a9;--bg:#0b0b0b;--line:#2b2b2b}}
body{margin:0;min-height:100vh;display:grid;place-items:center;background:var(--bg);color:var(--ink);
font:16px/1.6 Inter,system-ui,sans-serif;padding:24px 16px;box-sizing:border-box}
main{max-width:520px;text-align:center}
img{height:44px;margin-bottom:28px}
h1{font-size:26px;line-height:1.25;margin:0 0 12px}
p{color:var(--text-2);margin:0 0 24px}
a.btn{display:inline-block;padding:11px 20px;border-radius:999px;border:1px solid var(--line);color:var(--ink);
text-decoration:none;font-weight:600;margin:4px}
a.btn.main{background:var(--gold);border-color:var(--gold);color:#fff}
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

/** Relais public de la démonstration hébergée (ADR-0053) : adresse publique, pas un secret. */
export const RELAIS = "https://ragoria-demo.vercel.app";

/** Adresses candidates, sans doublon : le réglage du projet d'abord, puis le relais. */
export function adressesDemo(valeur = process.env.RAGORIA_DEMO_URL) {
  return [...new Set([adresseDemo(valeur), RELAIS].filter(Boolean))];
}

/** Première démonstration allumée (point de santé de l'API, sans compte), ou null. */
export async function demoAllumee(delai = 6000) {
  for (const cible of adressesDemo()) {
    try {
      const r = await fetch(`${cible}/api/v1/admin/health`, { redirect: "manual", signal: AbortSignal.timeout(delai) });
      if (r.status === 200) return cible;
    } catch {
      // arrêtée, injoignable ou trop lente : adresse suivante
    }
  }
  return null;
}

export async function GET() {
  const cible = await demoAllumee();
  if (cible) {
    return new Response(null, { status: 302, headers: { location: `${cible}/`, "cache-control": "no-store" } });
  }
  return page(
    "Démonstration arrêtée pour le moment",
    "La démonstration en ligne de Ragoria n'est pas allumée en ce moment. Écrivez-nous : nous l'ouvrons pour vous.",
    503,
  );
}
