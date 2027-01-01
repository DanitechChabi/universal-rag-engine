// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
import { describe, expect, it } from "vitest";
import { t } from "./i18n";
import { actionLabel, detailsText } from "./pages/Audit";
import { plainSpaces } from "./typography";

describe("journal d'audit lisible", () => {
  it("dit l'action en clair, et garde le code inconnu tel quel", () => {
    expect(actionLabel("ai.query")).toBe("Question posée");
    expect(actionLabel("task.assign")).toBe("Tâche confiée");
    expect(actionLabel("x.inconnu")).toBe("x.inconnu");
  });
  it("montre les détails comme des phrases courtes, sans bloc JSON", () => {
    expect(detailsText({ question: "Où sont les titres ?", source_id: null })).toBe("question : Où sont les titres ?");
    expect(detailsText({ nb_documents: 3, mode: "local" })).toBe("nb documents : 3 · mode : local");
    expect(detailsText({})).toBe("");
  });
  it("accorde le nombre d'entrées", () => {
    expect(t.audit.count(1, 1)).toBe("1 entrée");
    expect(t.audit.count(19, 19)).toBe("19 entrées");
    expect(t.audit.count(100, 240)).toBe("100 entrées affichées sur 240");
  });
});

describe("tableau de bord en mots simples", () => {
  const b = t.dashboard;
  it("accorde les réponses et nomme l'IA", () => {
    expect(b.answers(0, 0)).toBe("0 réponse");
    expect(b.answers(1, 0)).toBe("1 réponse, par l'IA locale");
    expect(b.answers(1200, 3).replace(/\s/g, " ")).toBe("1 200 réponses, dont 3 par une IA en ligne");
  });
  it("dit qu'il n'y a pas encore d'avis plutôt que « 0 👍, 0 👎 »", () => {
    expect(b.satisfactionHint(0, 0)).toBe("Aucun avis sur 30 jours");
    expect(plainSpaces(b.satisfactionHint(2, 1))).toBe("30 jours : 2 utiles, 1 à revoir");
  });
  it("nomme les services sans jargon", () => {
    expect(b.serviceNames.postgres).toBe("Base de données");
    expect(b.jobs).not.toContain("Tâches");
  });
});

describe("écran qui n'a pas pu charger", () => {
  it("propose de réessayer", async () => {
    const { render, screen, fireEvent } = await import("@testing-library/react");
    const { createElement } = await import("react");
    const { LoadError } = await import("./components/ui");
    let n = 0;
    render(createElement(LoadError, { onRetry: () => (n += 1) }));
    expect(screen.getByRole("alert").textContent).toContain("n'ont pas pu être chargées");
    fireEvent.click(screen.getByRole("button", { name: "Réessayer" }));
    expect(n).toBe(1);
  });
});
