// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
import { describe, expect, it } from "vitest";
import { heureRecharge, texteQuota, tonQuota } from "./quota";

describe("indicateur de questions restantes", () => {
  const recharge = "2026-12-22T00:00:00.000Z";
  it("dit combien il en reste, au singulier comme au pluriel", () => {
    expect(texteQuota({ restant: 27, quota: 30, recharge })).toBe("Il vous reste 27 questions sur 30 aujourd'hui.");
    expect(texteQuota({ restant: 1, quota: 30, recharge })).toBe("Il vous reste 1 question sur 30 aujourd'hui.");
  });
  it("donne l'heure du retour quand tout est utilisé", () => {
    const heure = heureRecharge(recharge)!;
    expect(heure).toMatch(/^\d{2}:\d{2}$/);
    expect(texteQuota({ restant: 0, quota: 30, recharge })).toBe(`Vous avez utilisé vos 30 questions du jour. Elles reviennent à ${heure}.`);
    expect(texteQuota({ restant: 0, quota: 30, recharge: "n'importe quoi" })).toBe(
      "Vous avez utilisé vos 30 questions du jour. Elles reviennent demain.",
    );
  });
  it("prévient quand il en reste peu", () => {
    expect(tonQuota({ restant: 10, quota: 30, recharge })).toBe("ok");
    expect(tonQuota({ restant: 3, quota: 30, recharge })).toBe("bas");
    expect(tonQuota({ restant: 0, quota: 30, recharge })).toBe("vide");
  });
});
