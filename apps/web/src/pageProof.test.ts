// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
import { describe, expect, it } from "vitest";
import core from "../../../core/src/urag_core/page_image.py?raw";
import { drawable, fitZoom, pageRange, pagesToTry, placesOnPage, proofPassages, readingSpan, textSpan, type PageWord } from "./pageProof";

/** Une page écrite en lignes : chaque signe fait 100 de large, chaque ligne 200 de haut. */
function page(...lines: string[]): PageWord[] {
  return lines.flatMap((line, n) =>
    [...line.matchAll(/\S+/g)].map((m): PageWord => [m[0], 500 + m.index * 100, 1000 + n * 300, 500 + (m.index + m[0].length) * 100, 1200 + n * 300]),
  );
}
const lines = (words: PageWord[], places: ReturnType<typeof placesOnPage>) =>
  places.map((p) =>
    words
      .filter((w) => w[1] >= p.left * 100 - 1 && w[3] <= (p.left + p.width) * 100 + 1 && w[2] >= p.top * 100 - 1 && w[4] <= (p.top + p.height) * 100 + 1)
      .map((w) => w[0])
      .join(" "),
  );

describe("la preuve sur la vraie page", () => {
  it("lit les pages d'une citation", () => {
    expect(pageRange("page 2")).toEqual([2, 2]);
    expect(pageRange("pages 4-6")).toEqual([4, 6]);
    expect([pageRange(""), pageRange(null), pageRange("diapositive 3"), pageRange("page 0")]).toEqual([null, null, null, null]);
  });

  it("cherche aussi sur la page d'avant quand l'extrait en reprend la fin", () => {
    expect(pagesToTry("page 2", "Article 2.")).toEqual([2]);
    expect(pagesToTry("pages 4-5", "… fin de la page 3.\n\nArticle 4.")).toEqual([4, 5, 3]);
    expect(pagesToTry("page 1", "… suite")).toEqual([1]);
    expect(pagesToTry("pages 10-40", "Tableau")).toEqual([10, 11, 12]); // jamais tout un document
    expect(pagesToTry(null, "… suite")).toEqual([]);
  });

  it("propose la lecture sur place pour les formats que le serveur sait dessiner, et eux seuls", () => {
    const known = [.../DRAWABLE = frozenset\(\{([^}]*)\}/.exec(core)![1]!.matchAll(/"(\.\w+)"/g)].map((m) => m[1]!);
    expect(known).toHaveLength(6);
    expect(known.every(drawable)).toBe(true);
    expect(["pdf", "PDF", "docx", ".txt", "xlsx", null, ""].map(drawable)).toEqual([true, true, false, false, false, false, false]);
  });

  it("surligne la phrase, un trait par ligne, et rien d'autre", () => {
    const words = page("Article 2 - Loyer. Le loyer mensuel est", "fixé à 450 000 FCFA, payable le 5", "de chaque mois. Article 3 - Durée.");
    const places = placesOnPage(words, [["Le loyer mensuel est fixé à 450 000 FCFA, payable le 5 de chaque mois."]]);
    expect(lines(words, places)).toEqual(["Le loyer mensuel est", "fixé à 450 000 FCFA, payable le 5", "de chaque mois."]);
    expect(places[0]).toEqual({ left: 24, top: 10, width: 20, height: 2 });
  });

  it("retrouve la phrase malgré la césure, les accents et les ligatures", () => {
    const words = page("Le loca-", "taire verse une caution. L’oﬃce", "du NOTAIRE la garde.");
    expect(lines(words, placesOnPage(words, [["Le locataire verse une caution."]]))).toEqual(["Le loca-", "taire verse une caution."]);
    expect(lines(words, placesOnPage(words, [["L'office du notaire la garde."]]))).toEqual(["L’oﬃce", "du NOTAIRE la garde."]);
  });

  it("choisit la bonne quand la même phrase revient deux fois", () => {
    const words = page("Lot 1. Le prix est de 10 000 FCFA.", "Lot 2, escalier et palier du second étage.", "Le prix est de 10 000 FCFA.");
    const excerpt = "Lot 2, escalier et palier du second étage.\nLe prix est de 10 000 FCFA.";
    const places = placesOnPage(words, [["Le prix est de 10 000 FCFA."]], excerpt);
    expect(places).toHaveLength(1);
    expect(places[0]!.top).toBe(16);
  });

  it("rassemble une phrase coupée par un en-tête", () => {
    const words = page("Le preneur doit prévenir le bailleur", "Commune de Rivemar 14", "trois mois avant son départ définitif.");
    const found = placesOnPage(words, [["Le preneur doit prévenir le bailleur trois mois avant son départ définitif."]]);
    expect(lines(words, found)).toEqual(["Le preneur doit prévenir le bailleur", "trois mois avant son départ définitif."]);
  });

  it("ne surligne rien quand la page ne dit pas cela : le document a pu changer depuis", () => {
    const words = page("Le loyer mensuel est désormais de 500 000 FCFA.");
    expect(placesOnPage(words, [["La caution est rendue dans les deux mois après l'état des lieux."]])).toEqual([]);
    expect(placesOnPage([], [["Le loyer mensuel est fixé à 450 000 FCFA."]])).toEqual([]); // page scannée
    expect(placesOnPage(words, [["le"]])).toEqual([]);
  });

  it("surligne la ligne d'un tableau, même rangé colonne par colonne dans le fichier", () => {
    const rows = page("Service     Dossiers  Mètres", "Finances    400       12,5", "Archives    1 250     31");
    expect(lines(rows, placesOnPage(rows, [["Archives", "1 250", "31"]]))).toEqual(["Archives 1 250 31"]);
    const byColumn = [...rows].sort((a, b) => a[1] - b[1] || a[2] - b[2]);
    expect(lines(rows, placesOnPage(byColumn, [["Finances", "400", "12,5"]]))).toEqual(["Finances 400 12,5"]);
  });

  it("part de ce qui est surligné dans l'extrait : phrases ou cases", () => {
    const answer = "Le loyer est de 450 000 FCFA [1].";
    expect(proofPassages("Objet du bail. Le loyer mensuel est fixé à 450 000 FCFA.", answer, 1)).toEqual([["Le loyer mensuel est fixé à 450 000 FCFA."]]);
    const table = "Poste | Montant\nLoyer mensuel | 450 000 FCFA\nCaution | 900 000 FCFA";
    expect(proofPassages(table, "Le loyer mensuel est de 450 000 FCFA [1].", 1)).toEqual([["Loyer mensuel", "450 000 FCFA"]]);
  });

  it("agrandit selon ce qui peut être lu : la largeur du texte, ou la hauteur des lettres d'un dépliant", () => {
    const a4 = { width: 1241, height: 1754, words: page("Le loyer mensuel est fixé à 450 000 FCFA, payable le 5 de chaque mois.") };
    expect(fitZoom(a4, [12, 88], 340)).toBeCloseTo(100 / 81);
    expect(fitZoom({ ...a4, words: [] }, [0, 100], 340)).toBe(1); // page scannée
    const small = a4.words.map(([w, x0, y0, x1]): PageWord => [w, x0, y0, x1, y0 + 100]);
    const spread = fitZoom({ width: 1754, height: 1241, words: small }, [5, 95], 340);
    expect(spread).toBeGreaterThan(2.5);
    expect(spread).toBeLessThanOrEqual(4);
  });

  it("montre des lignes entières sur un téléphone, ou la phrase seule quand la page est en colonnes", () => {
    const line = page("Le loyer mensuel est fixé à 450 000 FCFA, payable le 5 de chaque mois, sans relance.");
    const sentence = placesOnPage(line, [["Le loyer mensuel est fixé à 450 000 FCFA, payable le 5 de chaque mois"]]);
    expect(readingSpan(line, sentence)).toEqual(textSpan(line));
    const columns = page("Objet du contrat                                        Le loyer est de 450 000 FCFA");
    const right = placesOnPage(columns, [["Le loyer est de 450 000 FCFA"]]);
    expect(readingSpan(columns, right)).toEqual([right[0]!.left, right[0]!.left + right[0]!.width]);
    expect(readingSpan(line, [])).toEqual(textSpan(line));
  });

  it("donne les bords du texte", () => {
    expect(textSpan(page("Bonjour à tous"))).toEqual([5, 19]);
    expect(textSpan([])).toEqual([0, 100]);
  });
});
