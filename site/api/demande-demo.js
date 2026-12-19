// APERÇU SEULEMENT (branche jetable claude/apercu-acces-demo) : réponse simulée pour montrer l'écran
// des accès de la démonstration. Ne jamais mettre en production.
export async function POST() {
  return new Response(
    JSON.stringify({ login: "demo-261219-ab7k", password: "lagune-mangue-baobab-482", jours: 7, url: "/demo",
      courriel: true, entree: "apercu.ticket" }),
    { status: 201, headers: { "content-type": "application/json" } },
  );
}
export function GET() {
  return new Response("{}", { status: 405 });
}
