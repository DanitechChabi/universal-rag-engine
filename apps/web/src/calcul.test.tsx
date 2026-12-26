// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { askAgain, askedNumbers, calcClaims, calcText, type CalcSummary } from "./calcul";
import { Calculation } from "./components/Calculation";
import { highlightProof } from "./proof";
import { plainSpaces } from "./typography";

const sheet: CalcSummary = {
  type: "calcul",
  verifie: true,
  lignes: [
    { libelle: "Prix pour 12 personnes", termes: [{ t: "95 000", o: "document", r: 2 }, { t: "×" }, { t: "12", o: "question" }], resultat: "1\u202f140\u202f000", unite: "FCFA", etat: "juste" },
    { libelle: "Remise de 15 %", termes: [{ t: "1 140 000", o: "resultat" }, { t: "×" }, { t: "15\u202f%", o: "document", r: 2 }], resultat: "171\u202f000", unite: "FCFA", etat: "corrige", avant: "165\u202f600" },
    { libelle: "À payer", termes: [{ t: "1 140 000", o: "resultat" }, { t: "−" }, { t: "171 000", o: "resultat" }], resultat: "969\u202f000", unite: "FCFA", etat: "juste" },
  ],
};
const Q = "combien ca coute pour former 12 personnes sur excel ?";
const html = (x: Partial<CalcSummary> = {}, props: object = {}) => plainSpaces(renderToStaticMarkup(<Calculation sheet={{ ...sheet, ...x }} {...props} />));

describe("refaire avec un autre nombre", () => {
  it("retrouve le nombre de la question et le mot qui le suit", () => {
    expect(askedNumbers(Q, sheet)).toEqual([{ at: 29, text: "12", word: "personnes" }]);
  });
  it("repose la même question avec le nouveau nombre", () => {
    const n = askedNumbers(Q, sheet);
    expect(askAgain(Q, n, ["8"])).toBe("combien ca coute pour former 8 personnes sur excel ?");
    expect(askAgain(Q, n, ["1 200"])).toBe("combien ca coute pour former 1 200 personnes sur excel ?");
  });
  it("refuse une saisie qui n'est pas un nombre, et une question inchangée", () => {
    const n = askedNumbers(Q, sheet);
    for (const typed of ["", "douze", "8 ou 9", "-3", "12"]) expect(askAgain(Q, n, [typed])).toBeNull();
  });
  it("ne propose ni les nombres hors du calcul, ni ceux d'une date", () => {
    const dated: CalcSummary = { ...sheet, lignes: [{ libelle: "", termes: [{ t: "15 mars 2027", o: "question" }, { t: "−" }, { t: "10 jours", o: "document", r: 1 }], resultat: "5 mars 2027", etat: "juste" }] };
    expect(askedNumbers("la session du 15 mars 2027 pour 12 personnes", dated)).toEqual([]);
    expect(askedNumbers("bureau 4 : 12 personnes le 12 mars", sheet).map((x) => x.at)).toEqual([11]);
  });
  it("change plusieurs nombres sans décaler les autres", () => {
    const two: CalcSummary = { ...sheet, lignes: [{ libelle: "", termes: [{ t: "12", o: "question" }, { t: "×" }, { t: "3 jours", o: "question" }], resultat: "36", etat: "juste" }] };
    const q = "12 personnes pendant 3 jours";
    expect(askAgain(q, askedNumbers(q, two), ["100", "5"])).toBe("100 personnes pendant 5 jours");
  });
});

describe("preuve d'un chiffre du calcul", () => {
  const excerpt = "Durée : 3 jours. Prix : 95 000 FCFA par personne. Remise de 15 % à partir de 10 inscrits. Lieu : Cotonou.";
  it("surligne la phrase du document même si la réponse n'a pas de renvoi", () => {
    const hits = highlightProof(excerpt, "Il faut 969 000 FCFA.", 2, calcClaims(sheet, 2)).filter((x) => x.hit).map((x) => x.text);
    expect(hits).toEqual(["Prix : 95 000 FCFA par personne.", "Remise de 15 % à partir de 10 inscrits."]);
  });
  it("n'affirme rien d'une autre source", () => expect(calcClaims(sheet, 1)).toEqual([]));
});

describe("fiche de calcul", () => {
  it("montre l'origine de chaque chiffre et l'erreur corrigée", () => {
    const h = html({}, { onCite: () => {} });
    expect(h).toContain("Vérifié");
    expect(h).toContain("95 000, lu dans la source 2");
    expect(h.replaceAll("&#x27;", "'")).toContain("L'IA avait écrit 165 600. Ragoria a refait l'opération.");
    expect(h).not.toContain("<form");
  });
  it("dit ce qui reste à vérifier", () => {
    const lignes = [{ ...sheet.lignes[0], termes: [{ t: "45 000", o: "inconnu" as const }, { t: "×" }, { t: "12", o: "question" as const }] }, { ...sheet.lignes[2], etat: "non_verifie" as const }];
    const h = html({ verifie: false, ecart: true, lignes }).replaceAll("&#x27;", "'");
    for (const said of ["À vérifier", "Fiez-vous au calcul", "chiffre absent de vos documents", "n'a pas pu refaire"]) expect(h).toContain(said);
    expect(h).not.toContain("Vérifié<");
  });
  it("propose de changer le nombre sous la dernière réponse seulement", () => {
    expect(html({}, { question: Q, onAsk: () => {} })).toContain("Nouveau nombre : personnes");
    expect(html({}, { question: Q })).not.toContain("<form");
    expect(html({}, { question: Q, onAsk: () => {}, live: true })).not.toContain("<form");
  });
  it("se copie en texte", () => {
    expect(plainSpaces(calcText(sheet)).split("\n")[0]).toBe("Prix pour 12 personnes : 95 000 × 12 = 1 140 000 FCFA");
  });
});
