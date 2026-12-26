// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Aperçu des productions (ADR-0087). Les données sont celles que renvoie le serveur pour le même contenu
// (productionPreview.fixture.json, vérifié côté serveur par services/api/tests/test_livrables.py).
import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import fixture from "./productionPreview.fixture.json";
import { Code, Document, Page, RUNNABLE_CODE, Slides, SourcePeek, Workbook, inline, type Preview } from "./ProductionPreview";

const data = fixture as unknown as Record<string, Preview>;

describe("aperçu d'une production", () => {
  it("montre le classeur comme Excel et l'extrait d'une valeur touchée", () => {
    const peek = vi.fn();
    const { container } = render(<Workbook data={data.classeur} peek={peek} />);
    expect([...container.querySelectorAll(".pv-col")].map((c) => c.textContent)).toEqual(["A", "B", "C"]);
    expect([...container.querySelectorAll(".pv-head")].map((c) => c.textContent)).toEqual(["Seuil", "Montant (FCFA)", "Qui valide"]);
    const amount = screen.getByRole("button", { name: /^500.000$/ });
    expect(amount.closest("td")?.className).toContain("pv-num");
    fireEvent.click(amount);
    expect(peek).toHaveBeenCalledWith([2]);
    expect(amount.closest("td")?.className).toContain("is-picked");
    // Total des montants, comme la formule du fichier ; jamais de HTML venu de la réponse.
    expect(container.querySelector(".pv-total")?.textContent).toMatch(/2.500.000/);
    expect(container.querySelector("b")).toBeNull();
    expect(container.textContent).toContain("Directeur <b>admin</b>");
  });

  it("montre les diapositives avec leurs sources", () => {
    const peek = vi.fn();
    const { container } = render(<Slides data={data.diapositives} peek={peek} />);
    const slides = container.querySelectorAll(".pv-slide");
    expect(slides).toHaveLength(3); // couverture, « Qui valide », « Seuils »
    expect(slides[0].textContent).toContain("Achats");
    expect(slides[2].querySelector("table")).not.toBeNull();
    fireEvent.click(slides[1].querySelector(".pv-slide-foot")!);
    expect(peek).toHaveBeenCalledWith([2]);
  });

  it("affiche la page web dans un cadre isolé, version à publier d'abord", () => {
    const { container } = render(<Page conversationId="c1" messageId="m1" />);
    const frame = container.querySelector("iframe")!;
    expect(frame.getAttribute("sandbox")).toBe("");
    expect(frame.getAttribute("src")).toBe("/api/v1/conversations/c1/messages/m1/fichier?format=html&apercu=1");
    fireEvent.click(screen.getByRole("radio", { name: "Version de relecture" }));
    expect(container.querySelector("iframe")!.getAttribute("src")).toContain("format=html-relecture&apercu=1");
  });

  it("montre le code intact, ligne par ligne", () => {
    const { container } = render(<Code data={data.code} />);
    expect(container.querySelector("figcaption")?.textContent).toContain("seuils.py");
    const lines = [...container.querySelectorAll(".pv-line")].map((l) => l.textContent);
    expect(lines).toContain("print(liste[1])");
    expect(container.textContent).toContain("ne l'a pas exécuté");
  });

  it("exécute le code comme un artefact, dans un cadre fermé", () => {
    const runnable = { ...data.code, executable: true };
    const { container } = render(<Code data={runnable} conversationId="c1" messageId="m1" />);
    const frame = container.querySelector("iframe")!;
    expect(frame.getAttribute("sandbox")).toBe("allow-scripts"); // jamais allow-same-origin : origine opaque
    expect(frame.getAttribute("src")).toBe("/api/v1/conversations/c1/messages/m1/execution");
    fireEvent.click(screen.getByRole("tab", { name: "Code" }));
    expect(container.querySelector("iframe")).toBeNull();
    expect([...container.querySelectorAll(".pv-line")].map((l) => l.textContent)).toContain("print(liste[1])");
    // Code non exécutable (Python…) : le code seul, sans onglets.
    const { container: other } = render(<Code data={data.code} conversationId="c1" messageId="m1" />);
    expect(other.querySelector("iframe")).toBeNull();
    expect(other.querySelector('[role="tablist"]')).toBeNull();
    expect(RUNNABLE_CODE.test("Voici :\n```html\n<p>x</p>\n```")).toBe(true);
    expect(RUNNABLE_CODE.test("```python\nprint(1)\n```")).toBe(false);
  });

  it("montre le texte rédigé avec ses champs à compléter et ses renvois", () => {
    const peek = vi.fn();
    const { container } = render(<Document data={data.document} peek={peek} />);
    expect(container.querySelector("h3")?.textContent).toBe("Note de service");
    expect(container.querySelector("strong")?.textContent).toBe("achats");
    expect(container.querySelector("mark.pv-field")?.textContent).toBe("date");
    fireEvent.click(container.querySelector(".pv-refs")!);
    expect(peek).toHaveBeenCalledWith([1]);
  });

  it("montre l'extrait exact et la référence du document", () => {
    render(<SourcePeek ranks={[1]} sources={data.classeur.sources} onClose={() => {}} />);
    expect(screen.getByText(/trois devis sont obligatoires/)).toBeTruthy();
    expect(screen.getByText(/Procédure d'achat 2026 — page 3/)).toBeTruthy();
  });

  it("ne crée que du gras et des champs, rien d'autre", () => {
    const { container } = render(<p>{inline("<script>x</script> **a** [[b]]")}</p>);
    expect(container.querySelector("script")).toBeNull();
    expect(container.textContent).toBe("<script>x</script> a b");
  });
});
