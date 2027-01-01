// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
import { describe, expect, it } from "vitest";
import { maskSummary } from "./components/Masking";

describe("données masquées (ADR-0117)", () => {
  it("dit ce qui a été caché, du plus parlant au moins parlant", () => {
    expect(maskSummary({ telephone: 1, personne: 2 }).replace(/\s/g, " ")).toBe("2 personnes, 1 téléphone");
    expect(maskSummary({ courriel: 2, compte: 1, naissance: 1 }).replace(/\s/g, " ")).toBe("2 adresses électroniques, 1 compte bancaire, 1 date de naissance");
    expect(maskSummary({})).toBe("");
  });
});
