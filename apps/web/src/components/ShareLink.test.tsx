// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Partage par un lien (ADR-0101) : ce que le lien révèle, durée accordée, raisons d'arrêt, refus expliqué.
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { plainSpaces } from "../typography";
import { Reveals, closedReason, shortened, type SharedLink } from "./ShareLink";

afterEach(cleanup);
const shown = () => plainSpaces(document.body.textContent ?? "");
const link = (more: Partial<SharedLink>): SharedLink => ({
  id: "l1", titre: "Nos contrats", etat: "ouvert", raison: null, cree: "2026-12-01T00:00:00Z", maj: "2026-12-01T00:00:00Z", fin: "2026-12-31T00:00:00Z", documents: 1, ...more,
});

describe("partage par un lien", () => {
  it("dit ce que le lien donne à lire, ce qui manque et ce qu'aucun document ne confirme", () => {
    render(
      <Reveals
        data={{
          documents: [{ titre: "contrat-alpha", informations: 3 }, { titre: "contrat-beta", informations: 1 }, { titre: "annexe", informations: 0 }],
          a_completer: ["téléphone", "adresse"],
          a_verifier: 1,
        }}
      />,
    );
    expect(screen.getAllByRole("listitem").map((x) => plainSpaces(x.textContent ?? ""))).toEqual(["contrat-alpha3 informations", "contrat-beta1 information", "annexecité"]);
    expect(shown()).toContain("2 éléments restent à compléter : téléphone, adresse.");
    expect(shown()).toContain("1 information est à vérifier : aucun document ne la confirme.");
  });

  it("une page écrite sans document le dit, sans liste vide", () => {
    render(<Reveals data={{ documents: [], a_completer: [], a_verifier: 0 }} />);
    expect(screen.queryByRole("list")).toBeNull();
    expect(shown()).toContain("Cette page a été écrite sans vos documents.");
  });

  it("signale une durée accordée plus courte que demandée (essai)", () => {
    const now = Date.parse("2026-12-01T00:00:00Z");
    expect(shortened(365, "2026-12-31T00:00:00Z", now)).toBe(true);
    expect(shortened(30, "2026-12-30T23:59:00Z", now)).toBe(false);
  });

  it("explique pourquoi un lien ne s'ouvre plus", () => {
    expect(closedReason(link({ etat: "fini", raison: null }))).toBe("Arrivé à sa date de fin");
    expect(closedReason(link({ etat: "arrete", raison: "document" }))).toContain("ne vous est plus accessible");
    expect(closedReason(link({ etat: "arret", raison: "auteur" }))).toContain("réessaie tout seul");
    expect(closedReason(link({ etat: "arrete", raison: "inconnue" }))).toBe("Arrêté par vous");
  });
});
