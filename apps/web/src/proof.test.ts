// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
import { describe, expect, it } from "vitest";
import { citedPages, claims, highlightProof, tableProof, spelled, terms } from "./proof";

const BAIL =
  "Article 1 - Objet. Le bailleur donne à bail des locaux situés à Cotonou, quartier\nGanhi.\n\n" +
  "Article 2 - Loyer. Le loyer mensuel est fixé à 450 000 FCFA, payable le 5 de chaque mois.\n" +
  "Article 3 - Durée. Le bail prend effet le 1er janvier 2024 et arrive à échéance le 31/12/2026.";
const hits = (excerpt: string, answer: string, rank = 1) =>
  highlightProof(excerpt, answer, rank).filter((p) => p.hit).map((p) => p.text);

describe("surligneur de preuve", () => {
  it("surligne la phrase qui appuie l'affirmation, et elle seule", () => {
    expect(hits(BAIL, "Le loyer est de **450 000 FCFA** par mois, à payer le 5 [1].")).toEqual([
      "Le loyer mensuel est fixé à 450 000 FCFA, payable le 5 de chaque mois.",
    ]);
    expect(hits(BAIL, "Le bail se termine le 31/12/2026. [1]")).toEqual([
      "Le bail prend effet le 1er janvier 2024 et arrive à échéance le 31/12/2026.",
    ]);
  });

  it("ne surligne rien sans correspondance nette", () => {
    expect(hits(BAIL, "Le dépôt de garantie vaut trois mois [1].")).toEqual([]);
    expect(hits(BAIL, "Le locataire peut sous-louer.")).toEqual([]); // aucun renvoi : aucune preuve à montrer
    expect(hits(BAIL, "Le loyer est de 450 000 FCFA [2].")).toEqual([]); // renvoi vers une autre source
  });

  it("rend l'extrait à l'identique, retours à la ligne compris", () => {
    const pieces = highlightProof(BAIL, "Les locaux sont à Cotonou, quartier Ganhi [1]. Le loyer mensuel vaut 450 000 FCFA [1].", 1);
    expect(pieces.map((p) => p.text).join("")).toBe(BAIL);
    expect(pieces.filter((p) => p.hit)).toHaveLength(2);
    expect(pieces.find((p) => p.hit)?.text).toContain("quartier\nGanhi."); // phrase coupée par la mise en page du PDF
  });

  it("lit les renvois groupés, les listes et les tableaux", () => {
    expect(claims("- **Loyer** : 450 000 FCFA [1, 3]\n- Durée : trois ans [2]", 3)).toEqual(["-   Loyer   : 450 000 FCFA"]);
    expect(claims("| Loyer | 450 000 FCFA [1] |", 1)).toHaveLength(1);
    expect(claims("Le loyer est fixé [11].", 1)).toEqual([]);
  });

  it("rapproche les nombres et les mots malgré l'écriture", () => {
    expect([...terms("450\u202f000 FCFA mensuelles").keys()]).toEqual([...terms("450000 fcfa mensuel").keys()]);
    for (const [a, b] of [["22.000", "22 000"], ["1.234.567,50", "1 234 567,5"], ["4,50", "4.5"], ["100", "100"], ["31/12/2026", "31/12/2026"]])
      expect([...terms(a).keys()], a).toEqual([...terms(b).keys()]);
    expect([...terms("22.000").keys()]).not.toEqual([...terms("220").keys()]);
  });

  it("surligne un montant officiel écrit avec un point (« 22.000 FCFA »)", () => {
    const bareme = "Inscription au Registre du Commerce.\nRegistre A : 10.000 FCFA ;\nRegistre B (Société) : 22.000 FCFA ;\nDélai : 3 heures.";
    expect(hits(bareme, "- 22 000 FCFA pour une société (Registre B) [1]")).toEqual(["Registre B (Société) : 22.000 FCFA ;"]);
  });

  it("lit les nombres écrits en lettres, comme dans les lois (ADR-0110)", () => {
    for (const [words, n] of [["vingt-quatre", 24], ["soixante et onze", 71], ["quatre-vingt-dix-huit", 98], ["deux cent mille", 200000], ["mille neuf cent soixante", 1960], ["un million cinq cent mille", 1500000]] as const)
      expect(spelled(words), words).toBe(n);
    expect([...terms("dix pour cent").keys()]).not.toContain("#100");
    const loi = "Le salarié a droit à deux jours ouvrables de congé par mois.\nLes jeunes gens âgés de moins de 18 ans ont droit, s'ils le demandent, à un congé de trente jours ouvrables.";
    expect(hits(loi, "Les jeunes de moins de 18 ans ont droit à 30 jours ouvrables [1].")).toEqual([loi.split("\n")[1]]);
  });

  it("montre un tableau, la ligne et la case qui prouvent (ADR-0116)", () => {
    const fonds = "Tableau 3 : inventaire\nService | 2024 – Dossiers | 2024 – Mètres | 2025 – Dossiers | 2025 – Mètres\nFinances | 400 | 12,5 | | 14\nArchives | 1 250 | 31 | 1 300 | 33";
    const table = tableProof(fonds, "Les Finances occupent 14 mètres en 2025 [1].", 1)!;
    expect(table.caption).toBe("Tableau 3 : inventaire");
    expect(table.head).toHaveLength(5);
    expect(table.rows.map((r) => r.hit)).toEqual([true, false]);
    expect(table.rows[0].cells).toEqual(["Finances", "400", "12,5", "", "14"]); // la case vide garde sa place
    expect(table.rows[0].marks).toEqual([false, false, false, false, true]);
    expect(tableProof(fonds, "Bonjour [1].", 1)!.rows.some((r) => r.hit)).toBe(false); // rien de net : rien de surligné
  });

  it("laisse les passages ordinaires en texte", () => {
    for (const text of ["Le délai est de 48 heures.", "Une ligne | seule", "Choix a | b\nPuis un texte ordinaire.\nEt la suite."])
      expect(tableProof(text, "48 heures [1]", 1), text).toBeNull();
  });

  it("dit à quelles pages d'un document la réponse s'appuie", () => {
    const c = (document_id: string, pages: string | null) => ({ document_id, pages });
    const cites = [c("bail", "page 12"), c("bail", "page 2"), c("avenant", "p. 1"), c("bail", "page 2"), c("bail", "pages 4-5"), c("note", null)];
    expect(citedPages(cites, "bail")).toBe("2, 4-5, 12");
    expect(citedPages(cites, "avenant")).toBe("1");
    expect(citedPages(cites, "note")).toBe(""); // un texte sans pages : rien d'inventé
    expect(citedPages([...cites, c("bail", "page 30")], "bail")).toBe("2, 4-5, 12…");
  });
});
