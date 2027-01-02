// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Les mots de l'interface (ADR-0131) : ceux de la personne qui l'utilise, pas ceux de la machine.
import { describe, expect, it } from "vitest";
import launcher from "../../../services/desktop/src/urag_desktop/launcher.py?raw";
import { t } from "./i18n";
import { plainSpaces } from "./typography";

/** Tous les textes de l'interface, y compris ceux que composent les fonctions. */
function texts(node: unknown, path = ""): [string, string][] {
  if (typeof node === "string") return [[path, node]];
  if (typeof node === "function") {
    for (const args of [[2, 3, 4, 5], ["x", "y", "z", "w"], [["x"], ["y"]]]) {
      try {
        const said = (node as (...a: unknown[]) => unknown)(...args);
        if (typeof said === "string") return [[path, said]];
      } catch {
        // mauvais type d'argument : essai suivant
      }
    }
    return [];
  }
  if (node && typeof node === "object") return Object.entries(node).flatMap(([k, v]) => texts(v, `${path}.${k}`));
  return [];
}

describe("vocabulaire de l'interface", () => {
  const all = texts(t);

  it("relève bien les textes", () => expect(all.length).toBeGreaterThan(1500));

  it("parle de « vos documents » à la personne seule sur son ordinateur, et de « votre organisation » aux autres", () => {
    const sub = t.assistant.welcomeSub;
    expect(plainSpaces(sub("Mon espace"))).toContain("Posez une question sur vos documents, comme à un collègue.");
    expect(plainSpaces(sub(""))).toContain("sur vos documents");
    // Le nom n'y est pas : « les documents de Commune de Rivemar » ne se dit pas, et il est déjà dans le menu.
    expect(plainSpaces(sub("Commune de Rivemar"))).toContain("sur les documents de votre organisation, comme à un collègue.");
    // Le nom est celui que l'application Windows donne à l'espace d'une seule personne : les deux doivent rester les mêmes.
    expect(launcher).toContain('org_name: str = "Mon espace"');
  });

  it("dit « Agents IA » dans le menu : « agents » seul, ce sont les gens qui travaillent là", () => {
    expect(t.nav.agents).toBe("Agents IA");
    expect(t.agents.title).toBe("Agents IA");
  });

  it("dit « lu », jamais « indexé » : pour un archiviste, indexer, c'est choisir des mots-clés", () => {
    expect(all.filter(([, s]) => /\b(ré)?index(é|ée|és|ées|er|ation|ations|e|ent)?\b/i.test(s)).map(([k, s]) => `${k} : ${s}`)).toEqual([]);
  });
});
