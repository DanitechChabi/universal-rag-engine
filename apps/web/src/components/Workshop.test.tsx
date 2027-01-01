// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Atelier de code (ADR-0100) : code en couleurs, palette, origine des informations, erreurs à corriger.
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { useState } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Changes } from "../colors";
import { plainSpaces } from "../typography";
import { CodeText } from "./CodeText";
import fixture from "./productionPreview.fixture.json";
import { Site, type Preview } from "./ProductionPreview";
import { Doubts, WorkshopNotes, readMessage } from "./Workshop";

const page = (fixture as unknown as Record<string, Preview>).page;

const asked = (fn: ReturnType<typeof vi.fn>) => plainSpaces(String(fn.mock.lastCall?.[0]));
const shown = () => plainSpaces(document.body.textContent ?? "");
afterEach(cleanup);

describe("atelier de code", () => {
  it("colore le code sans en changer un caractère, et montre les couleurs", async () => {
    const css = '/* <b>note</b> */\n:root { --accent: rgb(138, 98, 12); }\n\na { color: #fff; }';
    const { container } = render(<pre><CodeText text={css} name="style.css" /></pre>);
    await waitFor(() => expect(container.querySelector(".hljs-comment")).not.toBeNull());
    expect(container.textContent).toBe(css);
    expect(container.querySelector("b")).toBeNull(); // jamais de HTML interprété
    const seen = [...container.querySelectorAll<HTMLElement>(".swatch")].map((x) => x.style.backgroundColor);
    expect(seen).toEqual(["rgb(138, 98, 12)", "rgb(255, 255, 255)"]);
  });

  it("numérote les lignes et garde un langage inconnu lisible", () => {
    const { container } = render(<CodeText text={"a\n\nb"} name="x.inconnu" numbered />);
    expect([...container.querySelectorAll(".pv-line")].map((x) => x.textContent)).toEqual(["a", " ", "b"]);
  });

  it("ne lit des messages du code exécuté que ce qu'il attend", () => {
    expect(readMessage("x")).toBeNull();
    expect(readMessage({ ragoria: "autre" })).toBeNull();
    expect(readMessage({ ragoria: "erreur", message: "m".repeat(900), fichier: "script.js", ligne: 3 })).toEqual({
      kind: "error",
      defect: { message: "m".repeat(300), fichier: "script.js", ligne: 3 },
    });
    expect(readMessage({ ragoria: "element", sources: [1, "2", null], averifier: "oui", texte: "Alpha" })).toEqual({
      kind: "element",
      picked: { sources: [1], unsure: false, text: "Alpha" },
    });
  });

  function Demo({ peek, onAsk }: { peek: (r: number[]) => void; onAsk: (q: string) => void }) {
    const [changes, setChanges] = useState<Changes>({});
    return <Site data={page} conversationId="c1" messageId="m1" changes={changes} onChange={setChanges} peek={peek} onAsk={onAsk} />;
  }

  it("montre le site, l'origine de ses informations et change ses couleurs en direct", () => {
    const peek = vi.fn();
    const onAsk = vi.fn();
    const { container } = render(<Demo peek={peek} onAsk={onAsk} />);
    const frame = container.querySelector("iframe")!;
    expect(frame.getAttribute("sandbox")).toBe("allow-scripts"); // jamais allow-same-origin
    expect(shown()).toContain("1 information tirée de vos documents · 1 à vérifier · 1 à compléter");
    const sent = vi.spyOn(frame.contentWindow!, "postMessage");
    fireEvent.click(screen.getByRole("button", { name: "Origine des informations" }));
    expect(sent).toHaveBeenCalledWith({ ragoria: "origine", actif: true }, "*");

    const hear = (data: unknown, source: Window | null = frame.contentWindow) =>
      act(() => void window.dispatchEvent(new MessageEvent("message", { data, source })));
    hear({ ragoria: "element", sources: [1], texte: "Trois devis" });
    expect(peek).toHaveBeenLastCalledWith([1]);
    hear({ ragoria: "element", sources: [], averifier: true, texte: "Réponse en deux jours." });
    expect(screen.getByRole("region", { name: "À vérifier" }).textContent).toContain("Réponse en deux jours.");
    hear({ ragoria: "erreur", message: "faux" }, window); // un autre émetteur n'est pas écouté
    expect(screen.queryByText(/faux/)).toBeNull();
    hear({ ragoria: "erreur", message: "menu is null", fichier: "script.js", ligne: 4 });
    fireEvent.click(screen.getByRole("button", { name: "Corriger" }));
    expect(asked(onAsk)).toBe("Corrige cette erreur dans script.js, ligne 4 : menu is null");

    fireEvent.change(screen.getByLabelText("Changer --accent"), { target: { value: "#143ca0" } });
    expect(sent).toHaveBeenLastCalledWith({ ragoria: "couleurs", valeurs: { "138,98,12": [20, 60, 160] } }, "*");
    fireEvent.click(screen.getByRole("tab", { name: "Code" }));
    expect(container.querySelector(".pv-code-file")?.textContent).toContain("--accent: rgb(20, 60, 160)");
    fireEvent.click(screen.getByRole("button", { name: "Remettre les couleurs d'origine" }));
    expect(container.querySelector(".pv-code-file")?.textContent).toContain("--accent: rgb(138, 98, 12)");
    // Le contrôle avant ouverture réunit ce qui manque et ce qui est à vérifier (ADR-0111).
    fireEvent.click(screen.getByRole("tab", { name: /^Contrôle/ }));
    fireEvent.click(screen.getByRole("button", { name: "Les retirer du site" }));
    expect(asked(onAsk)).toContain("Retire du site");
  });

  it("champs à compléter : la personne écrit ce que ses documents ne disent pas", () => {
    const onAsk = vi.fn();
    render(<Doubts doubts={[]} blanks={["téléphone", "adresse"]} onAsk={onAsk} />);
    const send = screen.getByRole("button", { name: "Compléter le site" });
    expect((send as HTMLButtonElement).disabled).toBe(true);
    fireEvent.change(screen.getByLabelText("téléphone"), { target: { value: "  +229 01  02 03 " } });
    fireEvent.click(send);
    expect(asked(onAsk)).toBe("Complète le site :\n- téléphone : +229 01 02 03");
  });

  it("sous la réponse : exemples repris, recherche envoyée, défaut restant", () => {
    const onAsk = vi.fn();
    render(
      <WorkshopNotes
        onAsk={onAsk}
        made={{
          type: "livrable",
          forme: "code",
          sans_document: true,
          requetes: ["python due date"],
          exemples: [{ titre: "datetime", url: "https://docs.python.org/3/", site: "docs.python.org", repris: true }],
          defauts: [{ fichier: "a.py", message: "parenthèse jamais fermée", ligne: 2 }],
        }}
      />,
    );
    const link = screen.getByRole("link", { name: /docs\.python\.org/ });
    expect(link.getAttribute("rel")).toContain("noopener");
    expect(shown()).toContain("Rien de vos documents n'est parti");
    expect(shown()).toContain("Écrit sans vos documents");
    fireEvent.click(screen.getByRole("button", { name: "Corriger" }));
    expect(asked(onAsk)).toBe("Corrige cette erreur dans a.py, ligne 2 : parenthèse jamais fermée");
  });

  it("sous la réponse : dit pourquoi aucun exemple n'a été trouvé", () => {
    render(
      <WorkshopNotes
        made={{ type: "livrable", forme: "code", requetes: ["css grid"], sans_exemple: "Quota du jour atteint (10 recherches web)." }}
      />,
    );
    expect(shown()).toContain("Écrit sans exemple d'Internet. Quota du jour atteint (10 recherches web).");
    expect(shown()).not.toContain("Recherche envoyée");
  });
});
