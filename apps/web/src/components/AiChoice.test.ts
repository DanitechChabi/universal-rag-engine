// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
import { describe, expect, it } from "vitest";
import { t } from "../i18n";
import { plainSpaces } from "../typography";
import { feel, memory, SERVICES, size, sold } from "./AiChoice";

const GO = 1024 ** 3;

describe("Choisir l'IA (ADR-0094) : des chiffres que l'on comprend", () => {
  it("annonce les tailles comme un téléchargement", () => {
    expect(size(1_184_000_000)).toBe("1,2 Go");
    expect(size(477_400_000)).toBe("477 Mo");
  });

  it("dit la mémoire comme sur la boîte de l'ordinateur", () => {
    expect(memory(7.8 * GO)).toBe("8 Go");
    expect(memory(15.6 * GO)).toBe("16 Go");
    expect(sold(7 * GO)).toBe("8 Go");
    expect(sold(14 * GO)).toBe("16 Go"); // seuil technique : on n'achète pas un ordinateur de 14 Go
  });

  it("compare la vitesse à celle de la lecture", () => {
    const f = t.aiChoice.local.feel;
    expect([feel(12), feel(3), feel(1)]).toEqual([f.fast, f.steady, f.slow]);
  });

  it("n'envoie chercher une clé que sur des pages chiffrées", () => {
    expect(SERVICES.every((s) => s.keys.startsWith("https://"))).toBe(true);
    expect(plainSpaces(t.aiChoice.title)).toBe("Qui répond à vos questions ?");
  });
});
