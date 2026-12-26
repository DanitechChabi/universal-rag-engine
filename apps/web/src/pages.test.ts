// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
import { describe, expect, it } from "vitest";
import { closestPage } from "./pages";

const everyone = () => true;
const user = (...roles: string[]) => roles.includes("user");

describe("adresse fausse : la page la plus proche", () => {
  it.each([
    ["/mes-comptes", "/parametres?section=connecteurs"],
    ["/mes-document", "/mes-documents"],
    ["/agnets", "/agents"],
    ["/agent", "/agents"],
    ["/T%C3%A2ches", "/taches"],
    ["/paramètre/profil", "/parametres"],
    ["/administraton", "/administration"],
    ["/xyzzy", null],
    ["/%E0%A4%A", null],
  ])("%s", (path, to) => expect(closestPage(path, everyone)?.to ?? null).toBe(to));

  it("jamais une page réservée à d'autres", () => {
    expect(closestPage("/administration-2", user)).toBeNull();
    expect(closestPage("/connecteur", user)).toBeNull();
    expect(closestPage("/tache", user)?.to).toBe("/taches");
  });
});
