// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Les mots de l'interface (ADR-0131) : ceux de la personne qui l'utilise, pas ceux de la machine.
import { describe, expect, it } from "vitest";
import { t } from "./i18n";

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

  it("dit « lu », jamais « indexé » : pour un archiviste, indexer, c'est choisir des mots-clés", () => {
    expect(all.filter(([, s]) => /\b(ré)?index(é|ée|és|ées|er|ation|ations|e|ent)?\b/i.test(s)).map(([k, s]) => `${k} : ${s}`)).toEqual([]);
  });
});
