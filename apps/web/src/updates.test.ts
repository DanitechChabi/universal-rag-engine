// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
import { beforeEach, describe, expect, it } from "vitest";
import { postponed } from "./components/Updates";
import { t } from "./i18n";
import { searchSettings } from "./settingsIndex";

const DAY = 86_400_000;

describe("mises à jour (ADR-0141)", () => {
  beforeEach(() => localStorage.clear());
  it("« Plus tard » laisse une semaine de calme, pour cette version seulement", () => {
    const now = Date.now();
    expect(postponed("0.6.0", now)).toBe(false);
    localStorage.setItem("ragoria.version-plus-tard", `0.6.0|${now}`);
    expect(postponed("0.6.0", now + 6 * DAY)).toBe(true);
    expect(postponed("0.6.0", now + 8 * DAY)).toBe(false);
    expect(postponed("0.7.0", now + DAY)).toBe(false);
    localStorage.setItem("ragoria.version-plus-tard", "illisible");
    expect(postponed("0.6.0", now)).toBe(false);
  });
  it("le réglage se trouve avec les mots de tous les jours", () => {
    for (const q of ["mise à jour", "nouvelle version"]) expect(searchSettings(q).map((x) => x.id)).toContain("fenetre");
  });
  it("la marche à suivre tient en trois gestes, avec les mots que Windows affiche", () => {
    expect(t.updates.steps).toHaveLength(3);
    expect(t.updates.steps.join(" ")).toMatch(/Informations complémentaires.*Exécuter quand même/);
  });
});
