// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Renouvellement de session (ADR-0122) : une seule fois pour tous les onglets, et jamais confondu avec une coupure.
import { afterEach, beforeEach, expect, test, vi } from "vitest";

let csrf = "a";
let valid = false;
const calls: string[] = [];
let onRefresh: () => Response | Promise<Response>;

beforeEach(() => {
  vi.resetModules();
  csrf = "a";
  valid = false;
  calls.length = 0;
  onRefresh = () => {
    valid = true;
    csrf = "b";
    return new Response("{}", { status: 200 });
  };
  vi.stubGlobal("document", { get cookie() { return `urag_csrf=${csrf}`; } });
  vi.stubGlobal("window", { dispatchEvent: vi.fn(), location: { search: "", pathname: "/", hash: "" } });
  vi.stubGlobal("navigator", {});
  vi.stubGlobal("fetch", async (url: string) => {
    calls.push(url);
    if (url.endsWith("/auth/refresh")) return onRefresh();
    return valid ? new Response('{"ok":true}', { status: 200 }) : new Response('{"code":"auth.required"}', { status: 401 });
  });
});
afterEach(() => vi.unstubAllGlobals());

const refreshes = () => calls.filter((c) => c.endsWith("/auth/refresh")).length;

test("des demandes simultanées ne renouvellent la session qu'une fois", async () => {
  const { api } = await import("./api");
  await Promise.all([api("/spaces"), api("/documents"), api("/users")]);
  expect(refreshes()).toBe(1);
});

test("la session est retrouvée en rouvrant la page", async () => {
  const { api } = await import("./api");
  await expect(api("/auth/me")).resolves.toEqual({ ok: true });
});

test("un onglet qui a attendu son tour ne renouvelle pas une seconde fois", async () => {
  vi.stubGlobal("navigator", {
    locks: {
      request: async (_name: string, turn: () => unknown) => {
        valid = true; // l'autre onglet vient de renouveler la session
        csrf = "c";
        return turn();
      },
    },
  });
  const { api } = await import("./api");
  await api("/spaces");
  expect(refreshes()).toBe(0);
});

test("réseau coupé pendant le renouvellement : pas de retour à la connexion", async () => {
  for (const broken of [() => Promise.reject(new TypeError("Failed to fetch")), () => new Response("", { status: 502 })]) {
    onRefresh = broken;
    const { api } = await import("./api");
    await expect(api("/spaces")).rejects.toBeInstanceOf(TypeError);
    expect(window.dispatchEvent).not.toHaveBeenCalled();
  }
});

test("session vraiment terminée : retour à la connexion", async () => {
  onRefresh = () => new Response("{}", { status: 401 });
  const { api, Unauthenticated } = await import("./api");
  await expect(api("/spaces")).rejects.toBeInstanceOf(Unauthenticated);
  expect(window.dispatchEvent).toHaveBeenCalledOnce();
});
