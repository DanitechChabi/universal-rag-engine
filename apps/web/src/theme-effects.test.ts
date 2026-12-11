import { describe, expect, it } from "vitest";
import { ribbonLive, ROADMAP, CATALOG } from "./components/Connectors";
import { applyDaylight, daylight } from "./daylight";
import { installSpotlight } from "./spotlight";

const at = (h: number, m = 0) => new Date(2026, 11, 11, h, m);

describe("heure dorée (ADR-0070)", () => {
  it("la lumière va de gauche à droite au fil de la journée", () => {
    expect(daylight(at(6))).toEqual({ x: 12, a: 0.7, phase: "aube" });
    expect(daylight(at(13)).x).toBe(50);
    expect(daylight(at(13)).a).toBe(1);
    expect(daylight(at(13)).phase).toBe("jour");
    expect(daylight(at(18)).phase).toBe("soir");
    expect(daylight(at(19, 59)).x).toBeGreaterThan(85);
    expect(daylight(at(9)).x).toBeLessThan(daylight(at(16)).x);
  });
  it("la nuit, elle se centre et s'adoucit", () => {
    for (const h of [0, 3, 5, 20, 23]) expect(daylight(at(h))).toEqual({ x: 50, a: 0.55, phase: "nuit" });
  });
  it("pose deux variables et la phase sur la racine", () => {
    const root = document.createElement("div");
    applyDaylight(at(13), root);
    expect(root.style.getPropertyValue("--sun-x")).toBe("50%");
    expect(root.style.getPropertyValue("--sun-a")).toBe("1");
    expect(root.dataset.daylight).toBe("jour");
  });
});

describe("ruban des connecteurs (ADR-0070)", () => {
  const now = Date.parse("2026-12-11T10:00:00Z");
  const src = (kind: string, status: string, minutesAgo: number | null, enabled = true) => ({
    kind,
    status,
    enabled,
    last_sync_at: minutesAgo === null ? null : new Date(now - minutesAgo * 60_000).toISOString(),
  });
  it("à jour, relié, en erreur : l'erreur l'emporte, puis la fraîcheur", () => {
    const live = ribbonLive(
      [
        src("google_drive", "active", 5),
        src("google_drive", "active", 90),
        src("notion", "active", 200),
        src("microsoft365", "active", 2),
        src("microsoft365", "error", 2),
        src("local_files", "active", 3),
        src("slack", "active", 1, false),
      ],
      now,
    );
    expect(live).toEqual({ google_drive: "fresh", notion: "on", microsoft365: "error", local_files: "on" });
  });
  it("la feuille de route n'est jamais présentée comme disponible", () => {
    for (const kind of ROADMAP) expect(CATALOG.find((e) => e.kind === kind)).toBeUndefined();
  });
});

describe("projecteur (ADR-0070)", () => {
  it("ne fait rien sans pointeur fin (écran tactile, jsdom)", () => {
    const stop = installSpotlight();
    expect(typeof stop).toBe("function");
    stop();
  });
});
