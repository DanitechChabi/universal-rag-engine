// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Visite de l'administration (ADR-0115) : rien n'atteint un serveur, aucun geste ne passe, et l'entreprise fictive se tient.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const sent: string[] = [];
let reply: (n: number) => Response;
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

/** Le mode est décidé au chargement de la page : chaque cas recharge les modules à son adresse. */
async function at(path: string) {
  window.history.replaceState(null, "", path);
  vi.resetModules();
  return { ...(await import("./api")), ...(await import("./visite")) };
}

beforeEach(() => {
  sent.length = 0;
  reply = () => json({ ok: true });
  vi.stubGlobal("fetch", async (url: string, init?: RequestInit) => {
    sent.push(`${init?.method ?? "GET"} ${url}`);
    return reply(sent.length);
  });
});
afterEach(() => {
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

type Rows = { items: { id: string; [k: string]: unknown }[] };

describe("dans la visite", () => {
  it("les écrans de gestion lisent l'entreprise fictive, jamais le serveur", async () => {
    const { api, VISITE } = await at("/visite/tableau-de-bord");
    expect(VISITE).toBe(true);
    const me = await api<{ roles: string[]; demo: boolean }>("/auth/me");
    expect(me.roles).toContain("org_admin");
    for (const path of [
      "/users", "/groups", "/spaces", "/sources", "/sources/connect", "/connexion/services", "/library", "/indexing", "/documents?limit=50&offset=0", "/renaming/batches?source_id=x",
      "/admin/dashboard", "/admin/entretien", "/admin/jobs", "/admin/backups", "/admin/naming-rules", "/admin/license", "/admin/license/shop", "/admin/settings",
      "/admin/settings/partage", "/admin/settings/recovery", "/admin/settings/retention", "/admin/settings/uploads", "/admin/mail", "/admin/scim", "/admin/auth/providers",
      "/admin/connect/apps", "/admin/ai", "/admin/ai/choice", "/admin/ai/local", "/admin/api-keys", "/admin/assistance", "/admin/assistance/message", "/admin/audit?&limit=100&offset=0",
    ])
      expect(await api(path), path).toBeTruthy();
    expect(sent).toEqual([]);
  });

  it("une modification est retenue ici, et dite", async () => {
    const { api, post, put, del, VISIT_KEPT } = await at("/visite/administration");
    const kept = vi.fn();
    window.addEventListener(VISIT_KEPT, kept);
    const gestures = [() => post("/users", { login: "x" }), () => put("/admin/settings", {}), () => del("/groups/1"), () => api("/users/1", { method: "PATCH", body: "{}" })];
    for (const gesture of gestures) await expect(gesture()).rejects.toMatchObject({ code: "visit.read_only", message: "Visite : rien n'a été enregistré." });
    expect(kept).toHaveBeenCalledTimes(4);
    expect(sent).toEqual([]);
    window.removeEventListener(VISIT_KEPT, kept);
  });

  it("une adresse inconnue est refusée sans être demandée au serveur", async () => {
    const { api } = await at("/visite");
    await expect(api("/conversations/42")).rejects.toMatchObject({ status: 404, code: "visit.unknown" });
    expect(sent).toEqual([]);
  });

  it("les liens directs vers le serveur et la sortie vers un paiement sont retenus", async () => {
    const { guardVisit, leave, VISIT_KEPT } = await at("/visite/documents");
    const kept = vi.fn();
    window.addEventListener(VISIT_KEPT, kept);
    const release = guardVisit();
    document.body.innerHTML = '<a id="s" href="/api/v1/documents/1/open"><b>Ouvrir</b></a><a id="f" href="https://ragoria.exemple.test/docs">API</a><a id="r" href="/">Retour</a>';
    const click = (id: string) => (document.querySelector(`#${id}`)!.firstElementChild ?? document.querySelector(`#${id}`)!).dispatchEvent(new MouseEvent("click", { bubbles: true, cancelable: true }));
    expect(click("s")).toBe(false);
    expect(click("f")).toBe(false);
    leave("https://paiement.exemple/commande");
    expect(kept).toHaveBeenCalledTimes(3);
    release();
    document.body.innerHTML = "";
    window.removeEventListener(VISIT_KEPT, kept);
  });

  it("les chiffres se recoupent d'un écran à l'autre", async () => {
    const { api, post } = await at("/visite");
    const sources = (await api<Rows>("/sources")).items as { id: string; documents: number; errors: number }[];
    const dash = await api<{ documents: { total: number; failed: number; by_status: Record<string, number> } }>("/admin/dashboard");
    const total = sources.reduce((n, s) => n + s.documents, 0);
    expect(dash.documents.total).toBe(total);
    expect(Object.values(dash.documents.by_status).reduce((a, b) => a + b)).toBe(total);
    for (const s of sources) {
      const page = await api<{ total: number; items: { id: string }[] }>(`/documents?source_id=${s.id}&limit=50`);
      expect(page.total).toBe(s.documents);
      expect((await api<{ access: unknown }>(`/documents/${page.items[0]!.id}`)).access).toBeTruthy();
      const xray = await api<{ people: number; audience: Record<string, number> }>(`/sources/${s.id}/xray`);
      if (xray.people <= 10) expect(xray.audience.many).toBe(0); // « plus de 10 » n'existe pas à sept
      expect(Object.values(xray.audience).reduce((a, b) => a + b)).toBe(s.documents);
    }
    expect((await api<{ total: number }>("/documents?status=failed")).total).toBe(dash.documents.failed);
    expect((await api<{ total: number }>("/documents?q=zzz")).total).toBe(0);
    const reach = await post<{ documents: number; spaces: unknown[] }>("/admin/api-keys/reach", { account_id: null, space_ids: [] });
    expect(reach).toMatchObject({ documents: total });
    const people = new Set((await api<Rows>("/users")).items.map((u) => u.id));
    for (const g of (await api<Rows>("/groups")).items) for (const m of g.members as string[]) expect(people.has(m)).toBe(true);
  });

  it("le journal garde des heures de bureau et ne porte que des adresses d'exemple", async () => {
    const { api } = await at("/visite");
    const log = await api<{ items: { at: string; ip: string }[] }>("/admin/audit?limit=100&offset=0");
    for (const e of log.items) {
      const d = new Date(e.at);
      expect(d.getHours()).toBeGreaterThanOrEqual(8);
      expect(d.getHours()).toBeLessThan(18);
      expect(d.getDay() % 6).not.toBe(0);
      expect(e.ip).toMatch(/^192\.0\.2\./); // plage réservée à la documentation
      expect(d.getTime()).toBeLessThanOrEqual(Date.now());
    }
    const all = JSON.stringify([await api("/users"), await api("/sources"), await api("/admin/mail"), await api("/admin/connect/apps"), await api("/admin/scim")]);
    for (const host of all.match(/[@/][a-z0-9.-]+\.[a-z]{2,}/g) ?? []) expect(host).toMatch(/exemple\.test$/);
  });
});

describe("hors de la visite", () => {
  it("une adresse qui ressemble à la visite reste l'application", async () => {
    const { api, VISITE } = await at("/visiteurs");
    expect(VISITE).toBe(false);
    await api("/auth/me");
    expect(sent).toEqual(["GET /api/v1/auth/me"]);
  });

  it("un refus sans motif, venu d'un relais, est retenté une fois", async () => {
    const { api, RELAY_PAUSE } = await at("/");
    RELAY_PAUSE.ms = 0;
    reply = (n) => (n === 1 ? new Response("<html>403</html>", { status: 403 }) : json({ ok: true }));
    expect(await api("/conversations", { method: "POST", body: "{}" })).toEqual({ ok: true });
    expect(sent.length).toBe(2);
  });

  it("deux refus du relais : le message ne parle pas de droits", async () => {
    const { api, RELAY, RELAY_PAUSE } = await at("/");
    RELAY_PAUSE.ms = 0;
    reply = () => new Response("<html>403</html>", { status: 403 });
    await expect(api("/conversations")).rejects.toMatchObject({ status: 403, code: RELAY, message: expect.stringContaining("Le réseau a refusé la demande") });
    expect(sent.length).toBe(2);
  });

  it("un vrai refus de Ragoria n'est pas retenté", async () => {
    const { api } = await at("/");
    reply = () => json({ code: "auth.forbidden", title: "Accès refusé" }, 403);
    await expect(api("/users")).rejects.toMatchObject({ status: 403, code: "auth.forbidden" });
    expect(sent.length).toBe(1);
  });
});
