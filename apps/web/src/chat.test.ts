// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
import { describe, expect, it } from "vitest";
import { openHref, parseSse, splitCitations } from "./chat";

describe("flux de réponse", () => {
  it("découpe les évènements, même coupés en plusieurs paquets", () => {
    const first = parseSse('event: meta\ndata: {"message_id":"m","conversation_id":"c","model":null}\n\nevent: token\ndata: {"te');
    expect(first.events).toHaveLength(1);
    expect(first.events[0].name).toBe("meta");
    const second = parseSse(first.rest + 'xt":"Le loyer"}\n\n');
    expect(second.events).toEqual([{ name: "token", data: { text: "Le loyer" } }]);
    expect(second.rest).toBe("");
  });

  it("isole les références sans interpréter de HTML", () => {
    expect(splitCitations("Loyer de 450 000 FCFA [1] et durée de 3 ans [2].")).toEqual([
      "Loyer de 450 000 FCFA ",
      1,
      " et durée de 3 ans ",
      2,
      ".",
    ]);
    // Un balisage éventuel reste du texte : React l'échappe à l'affichage.
    expect(splitCitations("<img src=x onerror=alert(1)> [1]")).toEqual(["<img src=x onerror=alert(1)> ", 1]);
  });
});

describe("ouverture d'un document cité", () => {
  it("à la page de l'extrait quand elle est connue", () => {
    expect(openHref("/api/v1", "d1", "page 3")).toBe("/api/v1/documents/d1/open#page=3");
    expect(openHref("/api/v1", "d1", "pages 4-6")).toBe("/api/v1/documents/d1/open#page=4");
  });
  it("sans fragment sinon", () => {
    expect(openHref("/api/v1", "d1", null)).toBe("/api/v1/documents/d1/open");
    expect(openHref("/api/v1", "d1", "")).toBe("/api/v1/documents/d1/open");
    expect(openHref("/api/v1", "d1", "page 0")).toBe("/api/v1/documents/d1/open");
  });
});

describe("évènements des analyses avancées (ADR-0061)", () => {
  it("démarche et relevé des versions lus dans le flux", () => {
    const releve = {
      type: "versions",
      document: { id: "d", title: "Politique" },
      ancienne: { id: "a", label: "du 01/12/2026 à 09:00", date: "2026-12-01T09:00:00" },
      actuelle: { id: "b", label: "version 3", date: "2026-12-10T09:00:00" },
      ajouts: 1,
      retraits: 0,
      modifications: 0,
      changements: [{ type: "ajout", avant: "", apres: "Une charte est signée." }],
    };
    const stream =
      'event: etape\ndata: {"phase": "plan", "questions": ["Quel délai ?"]}\n\n' +
      'event: etape\ndata: {"phase": "recherche", "index": 1, "total": 2, "question": "Q", "trouves": 3}\n\n' +
      `event: versions\ndata: ${JSON.stringify(releve)}\n\nevent: etape\ndata: {"phase": "redac`;
    const { events, rest } = parseSse(stream);
    expect(events.map((e) => e.name)).toEqual(["etape", "etape", "versions"]);
    expect(events[1]!.data).toMatchObject({ phase: "recherche", trouves: 3 });
    expect(events[2]!.data).toEqual(releve);
    expect(rest).toContain("redac"); // évènement incomplet gardé pour la lecture suivante
  });
});
