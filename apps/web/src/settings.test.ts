// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
import { describe, expect, it } from "vitest";
import { cadenceMinutes, freshness } from "./components/Connectors";
import { portrait, previewAnswer, type Preferences } from "./pages/Settings";
import { plainSpaces } from "./typography";

const none: Preferences = { longueur: null, presentation: null, ton: null, niveau: null, agent: null };

describe("aperçu vivant (ADR-0069)", () => {
  it("suit la longueur et la présentation", () => {
    expect(previewAnswer(none).points).toHaveLength(2);
    expect(previewAnswer(none).list).toBe(false);
    expect(previewAnswer({ ...none, longueur: "courte" }).points).toHaveLength(1);
    const long = previewAnswer({ ...none, longueur: "detaillee" });
    expect(long.points).toHaveLength(3);
    expect(long.list).toBe(true);
    expect(previewAnswer({ ...none, longueur: "detaillee", presentation: "paragraphes" }).list).toBe(false);
  });
  it("suit le ton et le niveau", () => {
    expect(previewAnswer({ ...none, ton: "direct" }).intro).toBeNull();
    expect(previewAnswer({ ...none, ton: "chaleureux" }).outro).not.toBeNull();
    expect(previewAnswer({ ...none, niveau: "simple" }).points[0]).toContain("Vous avez droit");
    expect(previewAnswer({ ...none, niveau: "expert" }).points[0]).toContain("ouvrables");
  });
});

describe("portrait de réponse", () => {
  it("dit les réglages en une phrase", () => {
    expect(plainSpaces(portrait(none, null))).toBe("Réglages d'origine : vous n'avez rien changé.");
    expect(portrait({ ...none, longueur: "courte", ton: "direct" }, null)).toBe(
      "L'assistant vous répond en allant à l'essentiel et sur un ton direct.",
    );
    expect(plainSpaces(portrait(none, "Juriste"))).toContain("l'agent « Juriste »");
  });
});

describe("anneau de fraîcheur", () => {
  const now = Date.parse("2026-12-11T12:00:00Z");
  const ago = (min: number) => new Date(now - min * 60_000).toISOString();
  it("suit la cadence de la base", () => {
    expect(cadenceMinutes("notion")).toBe(60);
    expect(cadenceMinutes("microsoft365")).toBe(15);
    expect(cadenceMinutes("local_files")).toBeNull();
  });
  it("se vide avec l'âge des données", () => {
    expect(freshness("notion", ago(15), "active", now)).toEqual({ level: "fresh", ratio: 0.75, minutes: 15 });
    expect(freshness("google_drive", ago(20), "active", now).level).toBe("aging");
    expect(freshness("google_drive", ago(45), "active", now).level).toBe("stale");
    expect(freshness("local_files", ago(500), "active", now).level).toBe("manual");
    expect(freshness("notion", null, "active", now).level).toBe("never");
    expect(freshness("notion", ago(1), "error", now).level).toBe("error");
  });
});
