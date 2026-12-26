// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
import { describe, expect, it } from "vitest";
import { t } from "./i18n";
import { ADMIN_TABS, FAMILIES, highlight, searchSettings, settingHref, SETTINGS, wordHit } from "./settingsIndex";

const first = (q: string) => searchSettings(q)[0]?.id;

describe("index des réglages", () => {
  it("les clés d'API se trouvent avec les mots d'un développeur (ADR-0084)", () => {
    expect(first("clé api")).toBe("cles-api");
    expect(first("révoquer clé")).toBe("cles-api");
    expect(first("quota api")).toBe("api");
    expect(settingHref(SETTINGS.find((s) => s.id === "cles-api")!)).toBe("/administration?onglet=api&reglage=cles-api");
  });

  it("chaque réglage a un identifiant unique, une famille connue et un onglet existant", () => {
    const ids = SETTINGS.map((s) => s.id);
    expect(new Set(ids).size).toBe(ids.length);
    for (const s of SETTINGS) {
      expect(FAMILIES.some((f) => f.id === s.family)).toBe(true);
      if (s.tab) {
        const tab = ADMIN_TABS.find((x) => x.id === s.tab);
        expect(tab, s.id).toBeTruthy();
        expect(tab?.family, s.id).toBe(s.family);
      } else expect(s.family).toBe("compte");
    }
  });

  it("chaque onglet a un nom, une phrase d'aide et au moins un réglage", () => {
    for (const tab of ADMIN_TABS) {
      expect(t.admin.tabs[tab.key]).toBeTruthy();
      expect(t.admin.tabHelp[tab.key]).toBeTruthy();
      expect(SETTINGS.some((s) => s.tab === tab.id), tab.id).toBe(true);
    }
  });

  it("trouve le réglage par ses mots, sans accents ni majuscules", () => {
    expect(first("internet")).toBe("recherche-web");
    expect(first("mot de passe oublié")).toBe("recuperation");
    expect(first("MOT DE PASSE")).toBe("recuperation");
    expect(first("sauvegarde")).toBe("sauvegardes");
    expect(first("duree conservation")).toBe("conservation");
    expect(first("budget")).toBe("plafonds");
    expect(first("qui voit")).toBe("espaces");
  });

  it("tolère une faute de frappe sur les mots assez longs", () => {
    expect(first("sauvegrade")).toBe("sauvegardes");
    expect(first("licnece")).toBe("licence");
    expect(wordHit("ia", "ie")).toBe(false);
  });

  it("un nom de famille liste ses réglages", () => {
    const ids = searchSettings("Système").map((s) => s.id);
    expect(ids).toEqual(expect.arrayContaining(["activite", "sauvegardes", "licence"]));
  });

  it("exige tous les mots et ne renvoie rien pour une saisie vide", () => {
    expect(searchSettings("")).toEqual([]);
    expect(searchSettings("  de la ")).toEqual([]);
    expect(searchSettings("sauvegarde zzzz")).toEqual([]);
  });

  it("donne l'adresse du bon écran", () => {
    const web = SETTINGS.find((s) => s.id === "recherche-web")!;
    expect(settingHref(web)).toBe("/administration?onglet=ia&reglage=recherche-web");
    const pwd = SETTINGS.find((s) => s.id === "mot-de-passe")!;
    expect(settingHref(pwd)).toBe("/parametres?reglage=mot-de-passe");
  });

  it("marque les mots trouvés dans le titre", () => {
    const parts = highlight("Recherche sur internet", "intern");
    expect(parts.filter((p) => p.hit).map((p) => p.text)).toEqual(["internet"]);
    expect(parts.map((p) => p.text).join("")).toBe("Recherche sur internet");
  });
});
