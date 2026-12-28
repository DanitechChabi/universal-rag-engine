// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Client de l'API (ADR-0023) : même origine, session par cookies HttpOnly uniquement.
// Le code ne lit ni ne stocke jamais de jeton ; seul le jeton anti-CSRF (cookie lisible) est
// renvoyé en en-tête sur les requêtes qui modifient.

import { signalKept, VISITE } from "./visite";

export const API = "/api/v1";

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    title: string,
  ) {
    super(title);
  }
}

export class Unauthenticated extends ApiError {
  constructor() {
    super(401, "auth.required", "Session expirée");
  }
}

function csrfToken(): string {
  const match = document.cookie.match(/(?:^|;\s*)urag_csrf=([^;]+)/);
  return match ? decodeURIComponent(match[1]) : "";
}

/** Session renouvelée, refusée par le serveur, ou serveur injoignable (la session, elle, est peut-être encore bonne). */
type Renewal = "ok" | "refused" | "offline";
let refreshing: Promise<Renewal> | null = null;

async function ask(): Promise<Renewal> {
  try {
    const r = await fetch(`${API}/auth/refresh`, {
      method: "POST",
      credentials: "same-origin",
      headers: { "X-CSRF-Token": csrfToken() },
    });
    return r.ok ? "ok" : r.status === 401 ? "refused" : "offline";
  } catch {
    return "offline";
  }
}

/** Un seul renouvellement à la fois, tous onglets compris : le jeton ne sert qu'une fois, et le serveur prend une
 *  seconde demande pour un vol (il ferme alors la session partout). Un onglet qui a attendu son tour trouve la session
 *  déjà renouvelée : le cookie anti-CSRF, changé à chaque fois, le lui dit. */
function refresh(): Promise<Renewal> {
  const before = csrfToken();
  const turn = async () => (csrfToken() !== before ? "ok" : ask());
  const locks = typeof navigator === "undefined" ? undefined : navigator.locks; // absents en http hors de l'ordinateur
  refreshing ??= (locks ? locks.request("urag:session", turn).then((x) => x) : turn()).finally(() => {
    refreshing = null;
  });
  return refreshing;
}

export const SESSION_EXPIRED = "urag:session-expiree";

/** Refus d'un relais du réseau (pare-feu, hébergeur) : la demande n'a pas atteint Ragoria. */
export const RELAY = "relay.refused";
export const RELAY_PAUSE = { ms: 700 };

/** Visite de l'administration (ADR-0115) : rien ne part vers le serveur, une adresse inconnue non plus. */
async function visit(path: string, method: string, sent: RequestInit["body"]): Promise<Response> {
  const { answer, preview } = await import("./visite-donnees");
  const body = method === "GET" ? answer(path) : preview(path, typeof sent === "string" ? JSON.parse(sent) : null);
  if (body === undefined && method !== "GET") {
    signalKept();
    throw new ApiError(409, "visit.read_only", "Visite : rien n'a été enregistré.");
  }
  if (body === undefined) throw new ApiError(404, "visit.unknown", "Ce détail n'est pas montré dans la visite.");
  return new Response(JSON.stringify(body), { headers: { "Content-Type": "application/json" } });
}

export async function raw(path: string, init: RequestInit = {}, retry = true, relayed = false): Promise<Response> {
  const method = (init.method ?? "GET").toUpperCase();
  if (VISITE) return visit(path, method, init.body);
  const headers = new Headers(init.headers);
  if (method !== "GET" && method !== "HEAD") headers.set("X-CSRF-Token", csrfToken());
  if (init.body && typeof init.body === "string" && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const response = await fetch(`${API}${path}`, { ...init, headers, credentials: "same-origin" });
  // « /auth/me » compris : en rouvrant Ragoria, le jeton court a expiré alors que la session dure encore.
  if (response.status === 401 && retry && (path === "/auth/me" || !path.startsWith("/auth/"))) {
    const renewed = await refresh();
    if (renewed === "ok") return raw(path, init, false, relayed);
    // Réseau coupé à ce moment-là : une panne à réessayer, pas une session expirée.
    if (renewed === "offline") throw new TypeError("renouvellement de session impossible : serveur injoignable");
    if (path === "/auth/me") throw new Unauthenticated();
    // Session expirée : l'application revient à l'écran de connexion (AuthProvider écoute cet évènement).
    window.dispatchEvent(new Event(SESSION_EXPIRED));
    throw new Unauthenticated();
  }
  if (!response.ok) {
    let code = "error";
    let title = ""; // jamais le texte de statut HTTP (anglais) : un message français à défaut
    let own = true;
    try {
      const body = await response.json();
      code = body.code ?? code;
      title = body.title ?? title;
    } catch {
      own = false; // réponse sans corps JSON
    }
    // Ragoria motive toujours ses refus : un 403 sans motif vient d'un relais, avant le serveur. Un nouvel essai, un seul.
    if (response.status === 403 && !own) {
      if (!relayed) {
        await new Promise((done) => setTimeout(done, RELAY_PAUSE.ms));
        return raw(path, init, retry, true);
      }
      throw new ApiError(403, RELAY, "Le réseau a refusé la demande avant qu'elle n'atteigne Ragoria. Réessayez dans un instant.");
    }
    if (response.status === 401) throw new Unauthenticated();
    // HTTP/2 n'a pas de texte de statut, et un relais peut remplacer le corps : jamais de message vide.
    if (!title) title = `Le serveur n'a pas pu répondre (erreur ${response.status}). Réessayez dans un instant.`;
    throw new ApiError(response.status, code, title);
  }
  return response;
}

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await raw(path, init);
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export const post = <T>(path: string, body?: unknown) =>
  api<T>(path, { method: "POST", body: body === undefined ? undefined : JSON.stringify(body) });

export const put = <T>(path: string, body?: unknown) =>
  api<T>(path, { method: "PUT", body: body === undefined ? undefined : JSON.stringify(body) });

export const del = <T>(path: string) => api<T>(path, { method: "DELETE" });

export type Me = {
  user_id: string;
  login: string;
  display_name: string;
  organization: string;
  roles: string[];
  ai_mode: string;
  web_search?: boolean; // recherche web proposée à l'utilisateur (ADR-0056)
  demo?: boolean; // démonstration publique (ADR-0047)
};
