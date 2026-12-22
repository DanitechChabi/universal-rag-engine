import { describe, expect, it } from "vitest";
import { accountState, looksLikeAddress, phoneOf, type Account } from "./components/PersonalAccounts";
import { isChatExport } from "./pages/Share";
import { dayChoices, sharedConfig } from "./pages/SharedAccountForm";

const base: Account = { id: "1", kind: "imap", account: "a@b.fr", status: "active", error: null, last_sync_at: "2026-12-22T08:00:00Z", documents: 10, waiting: 0 };

describe("mes comptes", () => {
  it("dit où en est un compte", () => {
    expect(accountState({ ...base, last_sync_at: null })).toMatchObject({ tone: "busy", ratio: null });
    expect(accountState({ ...base, waiting: 4 })).toMatchObject({ tone: "busy", ratio: 0.6, text: expect.stringContaining("6 sur 10") });
    expect(accountState(base)).toMatchObject({ tone: "ok", text: "10 conversations et pièces jointes, à jour" });
    expect(accountState({ ...base, documents: 0 }).text).toContain("Rien à lire");
    expect(accountState({ ...base, status: "error", error: "Refusé." })).toMatchObject({ tone: "error", text: "Refusé." });
  });
  it("attend une adresse complète avant d'interroger", () => {
    expect(["a@b", "a@b.", "a b@c.fr", "@c.fr", "a@b.f"].some(looksLikeAddress)).toBe(false);
    expect(looksLikeAddress(" ama@gmail.com ")).toBe(true);
  });
  it("montre le mode d'emploi du bon téléphone", () => {
    expect(phoneOf("Mozilla/5.0 (Linux; Android 11)")).toBe("android");
    expect(phoneOf("Mozilla/5.0 (iPhone; CPU iPhone OS 18_0)")).toBe("iphone");
  });
  it("reconnaît une discussion exportée à son nom", () => {
    for (const name of ["Discussion WhatsApp avec Marie.txt", "WhatsApp Chat - Marie.zip", "_chat.txt"]) expect(isChatExport({ name })).toBe(true);
    for (const name of ["Bail.pdf", "photos.zip", "IMG-WhatsApp.jpg", "message-whatsapp-12.txt"]) expect(isChatExport({ name })).toBe(false);
  });
  it("prépare une source partagée sans jamais y mettre le mot de passe", () => {
    const f = new FormData();
    for (const [k, v] of Object.entries({ address: "Contact@Ex.fr", password: "secret", folders: "Factures\n\n Clients ", days: "90" })) f.set(k, v);
    expect(sharedConfig("imap", f)).toEqual({ address: "contact@ex.fr", folders: ["Factures", "Clients"], days: 90, newsletters: false });
    expect(dayChoices(45).at(-1)).toEqual(["45", "45 jours"]);
    expect(dayChoices(365)).toHaveLength(4);
  });
});
