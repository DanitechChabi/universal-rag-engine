// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
import { describe, expect, it } from "vitest";
import type { Citation } from "./chat";
import { citedDocuments, keepsAsking, suggestions, unasked } from "./suggestions";

const cite = (rank: number, document_id: string, title: string | null, accessible = true): Citation => ({
  rank,
  document_id,
  title,
  pages: null,
  excerpt: null,
  accessible,
});

describe("suggestions « Pour aller plus loin »", () => {
  it("rien sans document cité", () => {
    expect(suggestions([])).toEqual([]);
  });

  it("documents cités uniques, accessibles et titrés, dans l'ordre des citations", () => {
    const docs = citedDocuments([cite(2, "b", "Bail"), cite(1, "a", "Avenant"), cite(3, "a", "Avenant"), cite(4, "x", null), cite(5, "y", "Caché", false)]);
    expect(docs).toEqual([
      { id: "a", name: "Avenant" },
      { id: "b", name: "Bail" },
    ]);
  });

  it("les autres questions du document, jamais celle qu'on vient de poser, même autrement (ADR-0148)", () => {
    const own = ["Quel est le loyer mensuel ?", "Quelle est la durée du bail ?", "Qu'est-ce qui est interdit ?"].map((text) => ({ text, place: "page 4" }));
    const left = (...asked: string[]) => unasked(own, asked).map((q) => q.text);
    expect(left("Quel est le loyer mensuel du bail ?")).toEqual([own[1]!.text, own[2]!.text]);
    expect(left("quel est le loyer mensuel", "La durée de ce bail ?")).toEqual([own[2]!.text]);
    expect(left("Qui signe le bail ?")).toHaveLength(3);
    expect(left()).toHaveLength(3);
    expect([null, undefined, "synthese", "chronologie"].map(keepsAsking)).toEqual([true, true, true, true]);
    expect(["papier", "code", "site", "redaction"].some(keepsAsking)).toBe(false);
  });

  it("un document : synthèse, extraction, chronologie, sans répéter l'analyse en cours", () => {
    const s = suggestions([cite(1, "a", "Bail entrepôt")]);
    expect(s.map((x) => x.task)).toEqual(["synthese", "extraction", "chronologie"]);
    expect(s[0]!.question).toBe("Fais la synthèse de « Bail entrepôt »");
    expect(s[0]!.docs).toEqual([{ id: "a", name: "Bail entrepôt" }]);
    expect(suggestions([cite(1, "a", "Bail")], "synthese").map((x) => x.task)).toEqual(["extraction", "chronologie"]);
  });

  it("après l'explication d'un papier : y répondre, plutôt que l'analyser encore", () => {
    const s = suggestions([cite(1, "a", "Courrier des impôts")], "papier");
    expect(s.map((x) => x.task)).toEqual(["redaction", null, null]);
    expect(s[0]!.question).toContain("« Courrier des impôts »");
    expect(s.every((x) => x.docs[0]!.id === "a")).toBe(true);
  });

  it("après un site ou un code : le faire évoluer ou le comprendre, sans restreindre les documents", () => {
    for (const task of ["site", "code"]) {
      const s = suggestions([cite(1, "a", "Catalogue"), cite(2, "b", "Tarifs")], task);
      expect(s).toHaveLength(3);
      expect(s.every((x) => x.task === null && x.docs.length === 0)).toBe(true);
      expect(s.some((x) => x.question.startsWith("Explique ce code"))).toBe(true);
    }
    expect(suggestions([], "code")).toHaveLength(3); // un code écrit sans document garde ses suites
  });

  it("plusieurs documents : la comparaison d'abord, au plus 5 documents", () => {
    const many = ["A", "B", "C", "D", "E", "F"].map((n, i) => cite(i + 1, n, `Doc ${n}`));
    const s = suggestions(many);
    expect(s[0]!.task).toBe("comparaison");
    expect(s[0]!.label).toBe("Comparer ces 5 documents");
    expect(s[0]!.question).toBe("Compare « Doc A », « Doc B », « Doc C », « Doc D » et « Doc E »");
    expect(s[0]!.docs).toHaveLength(5);
  });

  it("titre long raccourci dans l'étiquette, entier dans la question", () => {
    const title = "Contrat-cadre de prestations de maintenance des installations électriques 2026";
    const s = suggestions([cite(1, "a", title)]);
    expect(s[0]!.label.length).toBeLessThan(60);
    expect(s[0]!.question).toContain(title);
  });
});

describe("suggestions : pages web (ADR-0056)", () => {
  it("aucune analyse proposée pour une page web citée", () => {
    const web = { rank: 1, web: true, url: "https://a.exemple", document_id: "", title: "Page", pages: null, excerpt: "x" };
    expect(suggestions([web])).toEqual([]);
  });
});

describe("suggestions : analyses avancées (ADR-0061)", () => {
  it("un document qui a plusieurs versions : « Ce qui a changé » d'abord", () => {
    const s = suggestions([{ ...cite(1, "a", "Politique télétravail"), versions: 2 }]);
    expect(s[0]!.task).toBe("versions");
    expect(s[0]!.label).toBe("Ce qui a changé dans « Politique télétravail »");
    expect(s[0]!.docs).toEqual([{ id: "a", name: "Politique télétravail" }]);
    // Pas de nouvelle proposition de la même analyse juste après l'avoir faite.
    expect(suggestions([{ ...cite(1, "a", "P"), versions: 2 }], "versions").map((x) => x.task)).not.toContain("versions");
  });

  it("une seule version : rien à comparer", () => {
    expect(suggestions([{ ...cite(1, "a", "Bail"), versions: 1 }]).map((x) => x.task)).not.toContain("versions");
  });

  it("plusieurs documents : comparer, puis chercher les contradictions", () => {
    const s = suggestions([cite(1, "a", "Contrat"), cite(2, "b", "Avenant")]);
    expect(s.map((x) => x.task)).toEqual(["comparaison", "contradictions", "synthese"]);
    expect(s[1]!.question).toBe("Y a-t-il des contradictions entre « Contrat » et « Avenant » ?");
  });
});
