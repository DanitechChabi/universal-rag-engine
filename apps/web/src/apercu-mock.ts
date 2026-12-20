// APERÇU JETABLE : remplace l'API par des réponses enregistrées sur une vraie instance de test.
// Ne jamais fusionner ni déployer en production.
import data from "./apercu-captures.json";

type Cap = { status: number; body: unknown };
const caps = (data as { captures: Record<string, Cap> }).captures;
const sse = (data as { sse: Record<string, string> }).sse;
const real = window.fetch.bind(window);

function json(body: unknown, status = 200): Response {
  return new Response(status === 204 ? null : JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
}

function pick(question: string): string {
  const q = question.toLowerCase();
  const keys = Object.keys(sse);
  return sse[keys.find((k) => q.includes("devis") ? k.includes("devis") : q.includes("foncier") ? k.includes("foncier") : k.includes("congé")) ?? keys[0]];
}

window.fetch = async (input: RequestInfo | URL, init?: RequestInit) => {
  const url = new URL(typeof input === "string" ? input : input instanceof URL ? input.href : input.url, location.href);
  if (!url.pathname.startsWith("/api/v1")) return real(input, init);
  const path = url.pathname.slice(7) + url.search;
  const bare = url.pathname.slice(7);
  const method = (init?.method ?? "GET").toUpperCase();
  await new Promise((r) => setTimeout(r, 150));
  if (method === "POST" && bare === "/chat") {
    const body = JSON.parse(String(init?.body ?? "{}"));
    const text = pick(body.question ?? "");
    const enc = new TextEncoder();
    const blocks = text.split("\n\n").filter(Boolean);
    const stream = new ReadableStream({
      async start(ctrl) {
        for (const b of blocks) {
          ctrl.enqueue(enc.encode(b + "\n\n"));
          await new Promise((r) => setTimeout(r, 350));
        }
        ctrl.close();
      },
    });
    return new Response(stream, { status: 200, headers: { "content-type": "text/event-stream" } });
  }
  if (method !== "GET") return json({}, bare.startsWith("/auth/") ? 200 : 200);
  const hit = caps[path] ?? caps[bare];
  if (hit && hit.status < 400) return json(hit.body, hit.status);
  if (bare.startsWith("/documents")) return json(caps["/documents"].body);
  if (bare.startsWith("/conversations")) return json(caps["/conversations"].body);
  if (bare.startsWith("/tasks")) return json({ items: [], total: 0 });
  if (bare.startsWith("/admin/audit")) return json(caps["/admin/audit?limit=50&offset=0"].body);
  return json({ items: [] });
};
