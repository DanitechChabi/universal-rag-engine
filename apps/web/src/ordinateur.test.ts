// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
import { describe, expect, it } from "vitest";
import { cadenceMinutes, freshness } from "./components/Connectors";
import { lines, LOW_DISK, verdict, type Health } from "./components/HealthCard";
import { describe as say, sheets } from "./components/MyFolders";
import { t } from "./i18n";
import { searchSettings } from "./settingsIndex";
import { plainSpaces } from "./typography";

const now = new Date("2026-12-22T10:00:00Z").getTime();
const day = 86_400;
const folder = (over: object) => ({ count: 214, complete: true, kinds: { pdf: 170, photos: 44 }, newest: now / 1000 - day * 1.2, ...over });

describe("les dossiers de l'ordinateur", () => {
  it("se décrivent comme on en parlerait", () => {
    expect(plainSpaces(say(folder({}), now))).toBe("214 papiers · surtout des PDF · le dernier hier");
    expect(plainSpaces(say(folder({ count: 1, kinds: { word: 1 }, newest: now / 1000 }), now))).toBe("1 papier · le dernier aujourd'hui");
    expect(plainSpaces(say(folder({ count: 9, kinds: { pdf: 4, word: 3, excel: 2 } }), now))).toContain("un peu de tout");
    expect(plainSpaces(say(folder({ count: 36, kinds: { photos: 36 } }), now))).toContain("que des photos");
    expect(plainSpaces(say(folder({ count: 5000, complete: false }), now)).replace(/\s/g, " ")).toContain("Plus de 5 000 papiers");
    expect(say(folder({ newest: null }), now)).not.toContain("dernier");
  });
  it("la pile grandit avec le nombre de papiers, sans jamais dépasser six feuilles", () => {
    expect([0, 1, 4, 16, 64, 256, 1024, 1e6].map(sheets)).toEqual([1, 1, 2, 3, 4, 5, 6, 6]);
  });
  it("un dossier de l'ordinateur a sa propre cadence", () => {
    expect(cadenceMinutes("local_files", 3)).toBe(3);
    expect(cadenceMinutes("local_files", null)).toBeNull();
    const last = new Date(now - 60_000).toISOString();
    expect(freshness("local_files", last, "active", now, 3).level).toBe("fresh");
    expect(t.connectors.freshness("fresh", 1, 3)).toContain("tout seul");
  });
});

const fine: Health = {
  documents: 1507,
  index: { available: true, lost: 0, restoring: 0 },
  failed: { count: 0, items: [] },
  pending: 0,
  away: [],
  last_backup: new Date(now - day * 1000).toISOString(),
  disk: { free: 142e9, total: 476e9 },
  database_bytes: 1,
};

describe("l'état de Ragoria", () => {
  it("dit d'abord que tout va bien", () => {
    const all = lines(fine, true, now);
    expect(all.every((l) => l.tone === "ok")).toBe(true);
    expect(verdict(all, false)).toEqual({ tone: "ok", text: t.health.fine });
    expect(verdict(all, true).tone).toBe("busy");
  });
  it("met le plus grave en premier et compte les points à regarder", () => {
    const all = lines({ ...fine, index: { available: true, lost: 1, restoring: 0 }, disk: { free: LOW_DISK - 1, total: 1e11 }, last_backup: null }, true, now);
    expect(all.map((l) => [l.id, l.tone])).toEqual([["disk", "danger"], ["documents", "warn"], ["backup", "warn"]]);
    expect(verdict(all, true)).toEqual({ tone: "danger", text: t.health.wrong(3) }); // une lecture en cours ne cache pas un disque plein
  });
  it("ne parle de sauvegarde que là où Ragoria la fait lui-même", () => {
    expect(lines({ ...fine, last_backup: null }, false, now).some((l) => l.id === "backup")).toBe(false);
    expect(lines({ ...fine, last_backup: null, documents: 0 }, true, now).find((l) => l.id === "backup")!.tone).toBe("ok");
    expect(lines({ ...fine, last_backup: new Date(now - 12 * day * 1000).toISOString() }, true, now).find((l) => l.id === "backup")!.tone).toBe("warn");
  });
  it("nomme le disque débranché", () => {
    const away = lines({ ...fine, away: [{ name: "Clé", reason: "débranché" }] }, true, now)[0]!;
    expect([away.id, away.hint]).toEqual(["away", "débranché"]);
  });
  it("se trouve avec les mots de quelqu'un qui a un souci", () => {
    for (const q of ["réparer", "ça marche plus", "panne"]) expect(searchSettings(q)[0]?.id, q).toBe("etat");
    expect(searchSettings("raccourci clavier")[0]?.id).toBe("fenetre");
  });
});
