// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
import { describe, expect, it } from "vitest";
import { stageOf } from "./progress";
import { plainSpaces } from "./typography";

describe("progression d'une réponse (ADR-0080)", () => {
  it("attend la première étape du serveur", () => {
    expect(stageOf({ writing: false }).label).toBe("En pleine réflexion");
  });

  it("suit les étapes annoncées par le serveur", () => {
    expect(stageOf({ writing: false, progress: { etape: "reformulation" } }).label).toBe("Reformulation de votre question");
    expect(stageOf({ writing: false, progress: { etape: "recherche" } }).label).toBe("Recherche dans vos documents");
    expect(stageOf({ writing: false, progress: { etape: "comparaison" } }).kind).toBe("comparaison");
  });

  it("lecture : nombre de passages et documents lus, trois au plus", () => {
    const s = stageOf({
      writing: false,
      progress: { etape: "lecture", passages: 6, documents: ["Bail Alpha", "Avenant", "Courrier", "Facture"] },
    });
    expect(s.label).toBe("Lecture de 6 passages");
    expect(s.documents).toEqual(["Bail Alpha", "Avenant", "Courrier"]);
    expect(stageOf({ writing: false, progress: { etape: "lecture", passages: 1, documents: ["A"] } }).label).toBe("Lecture d'un passage");
  });

  it("lecture sans passage (catalogue, discussion) : le modèle réfléchit", () => {
    const s = stageOf({ writing: false, progress: { etape: "lecture", passages: 0, documents: [] } });
    expect(s.kind).toBe("reflexion");
    expect(s.label).toBe("En pleine réflexion");
  });

  it("le texte qui arrive l'emporte : rédaction", () => {
    expect(stageOf({ writing: true, progress: { etape: "lecture", passages: 4 } }).label).toBe("Rédaction de la réponse");
  });

  it("atelier de code : les étapes se voient même quand la réponse a commencé", () => {
    expect(plainSpaces(stageOf({ writing: false, progress: { etape: "exemples", requetes: ["css grid"], trouves: ["web.dev"] } }).label)).toBe(
      "Recherche d'exemples de code sur Internet : « css grid »",
    );
    expect(stageOf({ writing: true, progress: { etape: "controle" } }).label).toBe("Contrôle du code");
    expect(stageOf({ writing: true, progress: { etape: "style" } }).kind).toBe("style");
  });

  it("IA occupée : compte à rebours, puis retour à la lecture (ADR-0110)", () => {
    const s = stageOf({ writing: false, progress: { etape: "attente", secondes: 12 } });
    expect(plainSpaces(s.label)).toBe("L'IA est très demandée : votre question repart seule");
    expect([s.kind, s.countdown]).toEqual(["attente", 12]);
    expect(stageOf({ writing: false, progress: { etape: "attente" } }).label).toContain("Limite du service d'IA");
  });

  it("recherche web, puis lecture des pages", () => {
    expect(plainSpaces(stageOf({ writing: false, progress: { etape: "lecture", passages: 2 }, webPhase: "searching", webQuery: { text: "taux directeur", asked: true } }).label)).toBe(
      "Recherche sur le web : « taux directeur »",
    );
    expect(stageOf({ writing: false, webPhase: "answer" }).label).toBe("Lecture des pages web");
  });
});
