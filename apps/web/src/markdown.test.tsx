// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { Markdown, parseBlocks, plainText } from "./markdown";

const cite = (rank: number, key: string) => (
  <button key={key} className="cite">
    {rank}
  </button>
);

describe("mise en forme des réponses", () => {
  it("reconnaît paragraphes, listes, titres et tableaux", () => {
    const blocks = parseBlocks(
      "Synthèse [1].\n\n## Points\n- Loyer : **450 000 FCFA** [1]\n- Durée : 3 ans [2]\n\n| Critère | Bail A |\n|---|---|\n| Loyer | 450 000 [1] |",
    );
    expect(blocks.map((b) => b.kind)).toEqual(["p", "h", "ul", "table"]);
    expect(blocks[3]).toMatchObject({ head: ["Critère", "Bail A"], rows: [["Loyer", "450 000 [1]"]] });
  });

  it("tolère un tableau en cours de génération", () => {
    expect(parseBlocks("| A | B |").map((b) => b.kind)).toEqual(["p"]);
  });

  it("n'interprète jamais de HTML et transforme les renvois en citations", () => {
    const { container } = render(
      <Markdown text={'<img src=x onerror="alert(1)"> **gras** [2]\n\n1. un\n2. deux'} cite={cite} />,
    );
    expect(container.querySelector("img")).toBeNull();
    expect(container.textContent).toContain('<img src=x onerror="alert(1)">');
    expect(container.querySelector("strong")?.textContent).toBe("gras");
    expect(container.querySelector(".cite")?.textContent).toBe("2");
    expect(container.querySelectorAll("ol li")).toHaveLength(2);
  });

  it("copie un texte sans renvois ni marques", () => {
    expect(plainText("Le loyer est de **450 000 FCFA** [1][2].")).toBe("Le loyer est de 450 000 FCFA.");
  });
  it("signale les reconstitutions et les valeurs illisibles (ADR-0046)", () => {
    const { container } = render(<Markdown text="Le dossier doit être ⟦transmis au⟧ service, le ⟦illisible⟧ [1]." cite={cite} />);
    const mark = container.querySelector("mark.reconstructed")!;
    expect(mark.textContent).toBe("(reconstitué) transmis au");
    expect(mark.getAttribute("title")).toContain("Reconstitué");
    expect(container.querySelector(".illegible")!.textContent).toBe("illisible");
    expect(container.textContent).not.toContain("⟦");
  });
  it("affiche un bloc de code tel quel, sans l'interpréter ni y voir de renvois", () => {
    const text = "Voici :\n```html\n<script>alert(1)</script>\nliste[0] = **x**\n```\nFin [1].";
    expect(parseBlocks(text).map((b) => b.kind)).toEqual(["p", "code", "p"]);
    const { container } = render(<Markdown text={text} cite={cite} />);
    expect(container.querySelector("script")).toBeNull();
    expect(container.querySelector(".md-code code")?.textContent).toBe("<script>alert(1)</script>\nliste[0] = **x**");
    expect(container.querySelectorAll(".cite")).toHaveLength(1);
    // Bloc inachevé (génération en cours) : déjà affiché comme du code.
    expect(parseBlocks("```css\nbody {")).toEqual([{ kind: "code", lang: "css", text: "body {" }]);
  });

  it("renvois groupés « [1, 3] » rendus pendant la réponse", () => {
    const { container } = render(<Markdown text="Deux sources [1, 3]." cite={cite} />);
    expect([...container.querySelectorAll(".cite")].map((x) => x.textContent)).toEqual(["1", "3"]);
  });

  it("copie lisible : titres, italique, renvois groupés et reconstitutions", () => {
    expect(plainText("## Congés\nQuatre jours *ouvrables* [1, 2]. Montant ⟦illisible⟧, ⟦transmis au⟧ service.")).toBe(
      "Congés\nQuatre jours ouvrables. Montant [illisible], [reconstitué : transmis au] service.",
    );
  });
});
