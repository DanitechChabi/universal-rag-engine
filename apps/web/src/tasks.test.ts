// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
import { describe, expect, it } from "vitest";
import {
  cleanWorkflow,
  dueLabel,
  eventText,
  groupTasks,
  moveStep,
  progress,
  statusText,
  taskFromSuggestion,
  taskProblems,
  workflowFromTemplate,
  workflowProblems,
  type Task,
  type TaskEvent,
} from "./tasks";

const NOW = new Date(2026, 11, 10, 15, 0); // jeudi 10 décembre 2026

function task(over: Partial<Task>): Task {
  return {
    id: Math.random().toString(36),
    title: "Tâche",
    description: "",
    kind: "tache",
    status: "a_faire",
    priority: "normale",
    due_date: null,
    overdue: false,
    origin: "manuelle",
    decision: null,
    decided_at: null,
    created_at: "",
    updated_at: "",
    completed_at: null,
    created_by: null,
    assignee: null,
    assigned_to_me: true,
    unseen: false,
    document: null,
    conversation_id: null,
    workflow: null,
    can: { edit: true, status: true, decide: false, delete: true, comment: true },
    ...over,
  };
}

describe("échéances", () => {
  it("dit le retard, aujourd'hui, demain, le jour de la semaine, puis la date", () => {
    expect(dueLabel("2026-12-07", NOW)).toEqual({ text: "En retard de 3 jours", tone: "late" });
    expect(dueLabel("2026-12-09", NOW)).toEqual({ text: "En retard d'un jour", tone: "late" });
    expect(dueLabel("2026-12-10", NOW)).toEqual({ text: "Aujourd'hui", tone: "soon" });
    expect(dueLabel("2026-12-11", NOW)).toEqual({ text: "Demain", tone: "soon" });
    expect(dueLabel("2026-12-14", NOW)?.text).toMatch(/^Lundi/);
    expect(dueLabel("2026-12-31", NOW)).toEqual({ text: expect.stringMatching(/31 déc/), tone: "normal" });
    expect(dueLabel("2027-03-31", NOW)?.text).toMatch(/2027/);
    expect(dueLabel(null, NOW)).toBeNull();
  });

  it("range les tâches : en retard, cette semaine, plus tard, sans échéance, terminées", () => {
    const groups = groupTasks(
      [
        task({ title: "a", due_date: "2026-12-01" }),
        task({ title: "b", due_date: "2026-12-12" }),
        task({ title: "c", due_date: "2027-01-20" }),
        task({ title: "d" }),
        task({ title: "e", status: "terminee", due_date: "2026-12-01" }),
      ],
      NOW,
    );
    expect(groups.map((g) => [g.key, g.items.map((x) => x.title)])).toEqual([
      ["late", ["a"]],
      ["week", ["b"]],
      ["later", ["c"]],
      ["none", ["d"]],
      ["closed", ["e"]],
    ]);
  });
});

describe("états", () => {
  it("une validation affiche « À valider », puis sa décision", () => {
    expect(statusText({ kind: "validation", status: "a_faire", decision: null })).toBe("À valider");
    expect(statusText({ kind: "validation", status: "terminee", decision: "approuve" })).toBe("Approuvé");
    expect(statusText({ kind: "validation", status: "bloquee", decision: "corrections" })).toBe("Corrections demandées");
    expect(statusText({ kind: "tache", status: "bloquee", decision: null })).toBe("En attente");
  });

  it("avancement d'un circuit", () => {
    expect(progress([{ status: "terminee", decision: null }, { status: "a_faire", decision: null }, { status: "bloquee", decision: null }])).toEqual({
      done: 1,
      total: 3,
      percent: 33,
    });
    expect(progress([])).toEqual({ done: 0, total: 0, percent: 0 });
  });

  it("fil d'activité en phrases", () => {
    const base: TaskEvent = { id: 1, task_id: "t", task_title: "Relire", kind: "creation", body: "", data: {}, created_at: "", actor: { id: "u", name: "Awa" } };
    expect(eventText(base)).toBe("Awa a créé la tâche");
    expect(eventText({ ...base, task_id: null })).toBe("Awa a lancé le circuit");
    expect(eventText({ ...base, kind: "affectation", data: { a: "b" } }, new Map([["b", "Bob"]]))).toBe("Awa a confié la tâche à Bob");
    expect(eventText({ ...base, kind: "decision", data: { decision: "corrections" } })).toBe("Awa : corrections demandées");
    expect(eventText({ ...base, kind: "statut", data: { etat: "a_faire", corrections: true } })).toBe("L'étape « Relire » est rouverte pour corrections");
    expect(eventText({ ...base, kind: "echeance", data: { echeance: "2027-03-31" } })).toMatch(/31 mars 2027/);
    expect(eventText({ ...base, kind: "circuit", data: { etat: "termine" } })).toBe("Circuit terminé");
  });
});

describe("brouillons", () => {
  it("une suggestion préremplit le formulaire, sans rien créer", () => {
    const d = taskFromSuggestion(
      { kind: "validation", template: null, title: "Faire valider", due_date: "2027-03-31", priority: "haute", detail: "Par le directeur" },
      "moi",
      "m1",
    );
    expect(d).toMatchObject({ kind: "validation", title: "Faire valider", due_date: "2027-03-31", priority: "haute", assignee_id: "moi", message_id: "m1", origin: "suggestion" });
    expect(taskProblems(d)).toEqual([]);
    expect(taskProblems({ ...d, title: " x ", assignee_id: "" })).toHaveLength(2);
  });

  it("circuit : modèle, déplacement des étapes, contrôles", () => {
    const d = workflowFromTemplate({ key: "relecture", name: "Relecture", description: "", steps: [{ kind: "tache", title: "Relire" }, { kind: "validation", title: "Approuver" }] }, "moi");
    expect(d.template).toBe("relecture");
    expect(workflowProblems(d)).toEqual(["Donnez un titre d'au moins 3 caractères au circuit."]);
    const moved = moveStep(d.steps, 0, 1);
    expect(moved.map((s) => s.title)).toEqual(["Approuver", "Relire"]);
    expect(moveStep(d.steps, 0, -1)).toBe(d.steps);
    const body = cleanWorkflow({ ...d, title: "  Contrat  " });
    expect(body.title).toBe("Contrat");
    expect(body.steps[0]).toEqual({ kind: "tache", title: "Relire", assignee_id: "moi", due_date: null });
    expect(workflowProblems({ ...d, title: "Contrat", steps: d.steps.slice(0, 1) })).toContain("Un circuit compte au moins 2 étapes.");
  });
});
