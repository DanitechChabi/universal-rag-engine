// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
import { describe, expect, it } from "vitest";
import { ribbonLive, ROADMAP, CATALOG } from "./components/Connectors";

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
