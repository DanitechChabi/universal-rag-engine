// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
import { describe, expect, it } from "vitest";
import { agendaHref, calendarLeaf, countdown, upcoming, type Deadline } from "./papers";

const base: Deadline = { genre: "paiement", date: "2027-01-15", jours_restants: 24, delai_jours: null, estimee: false, phrase: "…", rappel: null };

describe("échéances d'un papier", () => {
  it("dit le compte à rebours en mots simples", () => {
    const say = (n: number | null, over: Partial<Deadline> = {}) => countdown({ ...base, jours_restants: n, ...over });
    expect(say(0)).toEqual({ text: "C'est aujourd'hui", tone: "urgent" });
    expect(say(1)).toEqual({ text: "C'est demain", tone: "urgent" });
    expect(say(3).tone).toBe("urgent");
    expect(say(12)).toEqual({ text: "Dans 12 jours", tone: "proche" });
    expect(say(24).tone).toBe("loin");
    expect(say(90).text).toBe("Dans 3 mois environ");
    expect(say(1280).text).toBe("Dans 4 ans environ");
    expect(say(-1)).toEqual({ text: "C'était hier", tone: "passe" });
    expect(say(-9).text).toBe("Dépassé de 9 jours");
    expect(say(null, { delai_jours: 15 }).text).toBe("Délai : 15 jours");
    expect(say(-9, { rappel: { id: "x", regle: true } })).toEqual({ text: "Réglé", tone: "regle" });
  });

  it("n'ajoute l'année que si elle change", () => {
    const now = new Date(2026, 11, 22);
    expect(calendarLeaf("2026-12-31", now)).toMatchObject({ day: "31", month: "déc" });
    expect(calendarLeaf("2027-01-15", now)).toMatchObject({ day: "15", month: "janv 2027", full: "vendredi 15 janvier 2027" });
  });

  it("ne garde que ce qui reste à faire", () => {
    const items = [
      { ...base, jours_restants: -40 },
      { ...base, jours_restants: -2 },
      { ...base, jours_restants: 1, rappel: { id: "a", regle: true } },
      { ...base, jours_restants: 5 },
      { ...base, jours_restants: null, date: null },
      { ...base, jours_restants: 9 },
      { ...base, jours_restants: 30 },
    ];
    expect(upcoming(items).map((d) => d.jours_restants)).toEqual([-2, 5, 9]);
  });

  it("adresse de l'évènement pour l'agenda", () => {
    expect(agendaHref("/api/v1", "abc", "2027-01-15")).toBe("/api/v1/documents/abc/papier/agenda.ics?jour=2027-01-15");
  });
});
