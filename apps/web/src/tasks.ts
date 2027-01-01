// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Workflows (ADR-0062) : tâches, circuits, actions suggérées — types partagés et logique d'affichage, sans rendu.
import { api } from "./api";

export type TaskStatus = "bloquee" | "a_faire" | "en_cours" | "terminee" | "annulee";
export type TaskKind = "tache" | "validation";
export type Priority = "basse" | "normale" | "haute";
export type Decision = "approuve" | "corrections" | "refuse";
export type WorkflowStatus = "en_cours" | "termine" | "refuse" | "annule";
export type Person = { id: string; name: string };

export type TaskEvent = {
  id: number;
  task_id: string | null;
  task_title: string | null;
  kind: "creation" | "commentaire" | "affectation" | "statut" | "echeance" | "decision" | "modification" | "circuit";
  body: string;
  data: Record<string, unknown>;
  created_at: string;
  actor: Person | null;
};

export type StepSummary = {
  id: string;
  position: number;
  title: string;
  kind: TaskKind;
  status: TaskStatus;
  decision: Decision | null;
  assignee: Person | null;
};

export type Task = {
  id: string;
  title: string;
  description: string;
  kind: TaskKind;
  status: TaskStatus;
  priority: Priority;
  due_date: string | null;
  overdue: boolean;
  origin: "manuelle" | "suggestion" | "circuit";
  decision: Decision | null;
  decided_at: string | null;
  created_at: string;
  updated_at: string;
  completed_at: string | null;
  created_by: Person | null;
  assignee: Person | null;
  assigned_to_me: boolean;
  unseen: boolean;
  document: { id: string | null; title: string | null; hidden?: boolean } | null;
  conversation_id: string | null;
  workflow: { id: string; title: string; status: WorkflowStatus; position: number; steps?: StepSummary[] } | null;
  can: { edit: boolean; status: boolean; decide: boolean; delete: boolean; comment: boolean };
  events?: TaskEvent[];
};

export type Workflow = {
  id: string;
  title: string;
  description: string;
  template: string | null;
  status: WorkflowStatus;
  created_by: Person | null;
  created_at: string;
  updated_at: string;
  completed_at: string | null;
  document: Task["document"];
  current_position: number | null;
  steps: Task[];
  can_cancel: boolean;
  conversation_id?: string | null;
  events?: TaskEvent[];
};

export type WorkflowTemplate = {
  key: string;
  name: string;
  description: string;
  steps: { kind: TaskKind; title: string }[];
};

export type Suggestion = {
  kind: "tache" | "validation" | "circuit";
  template: string | null;
  title: string;
  due_date: string | null;
  priority: Priority;
  detail: string;
};

export type Suggestions = { items: Suggestion[]; available: boolean; cached: boolean };

export type TaskDraft = {
  title: string;
  description: string;
  kind: TaskKind;
  priority: Priority;
  due_date: string;
  assignee_id: string;
  document_id: string | null;
  message_id: string | null;
  origin: "manuelle" | "suggestion";
};

export type StepDraft = { key: string; kind: TaskKind; title: string; assignee_id: string; due_date: string };

export type WorkflowDraft = {
  title: string;
  description: string;
  template: string | null;
  document_id: string | null;
  message_id: string | null;
  steps: StepDraft[];
};

export type View = "moi" | "confiees" | "circuits" | "toutes";
export type Summary = { open: number; unseen: number; overdue: number };

export const LIMITS = { title: 200, description: 4000, comment: 2000, steps: 8 } as const;

export const summaryQuery = {
  queryKey: ["tasks", "summary"],
  queryFn: () => api<Summary>("/tasks/summary"),
  staleTime: 30_000,
  refetchInterval: 60_000,
};
export const peopleQuery = {
  queryKey: ["tasks", "people"],
  queryFn: () => api<{ items: (Person & { me: boolean })[] }>("/tasks/people"),
  staleTime: 300_000,
};
export const workflowTemplatesQuery = {
  queryKey: ["tasks", "templates"],
  queryFn: () => api<{ items: WorkflowTemplate[] }>("/tasks/templates"),
  staleTime: 3_600_000,
};

let seq = 0;
const stepKey = () => `s${++seq}`;

/** Échéance lisible et relative : « Aujourd'hui », « Demain », « En retard de 3 jours », « ven. 12 mars ». */
export function dueLabel(due: string | null, now = new Date()): { text: string; tone: "late" | "soon" | "normal" } | null {
  if (!due) return null;
  const [y, m, d] = due.split("-").map(Number);
  const day = new Date(y!, m! - 1, d!);
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  const diff = Math.round((day.getTime() - today.getTime()) / 86_400_000);
  if (diff < 0) return { text: diff === -1 ? "En retard d'un jour" : `En retard de ${-diff} jours`, tone: "late" };
  if (diff === 0) return { text: "Aujourd'hui", tone: "soon" };
  if (diff === 1) return { text: "Demain", tone: "soon" };
  const sameYear = day.getFullYear() === today.getFullYear();
  const text = day.toLocaleDateString("fr-FR", {
    weekday: diff < 7 ? "long" : "short",
    day: "numeric",
    month: diff < 7 ? undefined : "short",
    year: sameYear ? undefined : "numeric",
  });
  return { text: diff < 7 ? text.charAt(0).toUpperCase() + text.slice(1) : text, tone: diff < 3 ? "soon" : "normal" };
}

export const STATUS_LABEL: Record<TaskStatus, string> = {
  bloquee: "En attente",
  a_faire: "À faire",
  en_cours: "En cours",
  terminee: "Terminée",
  annulee: "Annulée",
};
export const DECISION_LABEL: Record<Decision, string> = {
  approuve: "Approuvé",
  corrections: "Corrections demandées",
  refuse: "Refusé",
};
export const WORKFLOW_LABEL: Record<WorkflowStatus, string> = {
  en_cours: "En cours",
  termine: "Terminé",
  refuse: "Refusé",
  annule: "Annulé",
};
export const PRIORITY_LABEL: Record<Priority, string> = { basse: "Basse", normale: "Normale", haute: "Haute" };

/** État affiché d'une tâche : la décision l'emporte pour une validation close. */
export function statusText(t: Pick<Task, "status" | "decision" | "kind">): string {
  if (t.kind === "validation" && t.decision && t.status !== "a_faire" && t.status !== "en_cours") {
    return DECISION_LABEL[t.decision];
  }
  if (t.kind === "validation" && (t.status === "a_faire" || t.status === "en_cours")) return "À valider";
  return STATUS_LABEL[t.status];
}

/** Groupes de la liste « À faire » : en retard, cette semaine, plus tard, sans échéance, terminées. */
export function groupTasks(items: Task[], now = new Date()): { key: string; label: string; items: Task[] }[] {
  const groups: Record<string, Task[]> = { late: [], week: [], later: [], none: [], closed: [] };
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime();
  for (const t of items) {
    if (t.status === "terminee" || t.status === "annulee") groups.closed!.push(t);
    else if (!t.due_date) groups.none!.push(t);
    else {
      const [y, m, d] = t.due_date.split("-").map(Number);
      const diff = Math.round((new Date(y!, m! - 1, d!).getTime() - today) / 86_400_000);
      (diff < 0 ? groups.late! : diff < 7 ? groups.week! : groups.later!).push(t);
    }
  }
  const labels: Record<string, string> = {
    late: "En retard",
    week: "Cette semaine",
    later: "Plus tard",
    none: "Sans échéance",
    closed: "Terminées",
  };
  return Object.entries(groups)
    .filter(([, list]) => list.length > 0)
    .map(([key, list]) => ({ key, label: labels[key]!, items: list }));
}

/** Avancement d'un circuit : étapes closes / total, et pourcentage pour la barre. */
export function progress(steps: Pick<Task, "status" | "decision">[]): { done: number; total: number; percent: number } {
  const done = steps.filter((s) => s.status === "terminee").length;
  const total = steps.length;
  return { done, total, percent: total ? Math.round((100 * done) / total) : 0 };
}

export function emptyTask(me: string, links: Partial<TaskDraft> = {}): TaskDraft {
  return {
    title: "",
    description: "",
    kind: "tache",
    priority: "normale",
    due_date: "",
    assignee_id: me,
    document_id: null,
    message_id: null,
    origin: "manuelle",
    ...links,
  };
}

/** Formulaire prérempli depuis une suggestion : la personne choisit qui, corrige, puis crée. */
export function taskFromSuggestion(s: Suggestion, me: string, messageId: string | null): TaskDraft {
  return emptyTask(me, {
    title: s.title,
    description: s.detail,
    kind: s.kind === "validation" ? "validation" : "tache",
    priority: s.priority,
    due_date: s.due_date ?? "",
    message_id: messageId,
    origin: "suggestion",
  });
}

export function workflowFromTemplate(t: WorkflowTemplate | null, me: string, links: Partial<WorkflowDraft> = {}): WorkflowDraft {
  const steps = t
    ? t.steps.map((s) => ({ key: stepKey(), kind: s.kind, title: s.title, assignee_id: me, due_date: "" }))
    : [
        { key: stepKey(), kind: "tache" as const, title: "", assignee_id: me, due_date: "" },
        { key: stepKey(), kind: "validation" as const, title: "", assignee_id: me, due_date: "" },
      ];
  return { title: "", description: "", template: t?.key ?? null, document_id: null, message_id: null, steps, ...links };
}

export function newStep(me: string): StepDraft {
  return { key: stepKey(), kind: "tache", title: "", assignee_id: me, due_date: "" };
}

/** Déplace une étape d'un cran (sans sortir de la liste). */
export function moveStep(steps: StepDraft[], index: number, by: -1 | 1): StepDraft[] {
  const to = index + by;
  if (to < 0 || to >= steps.length) return steps;
  const out = [...steps];
  [out[index], out[to]] = [out[to]!, out[index]!];
  return out;
}

/** Problèmes bloquants (mêmes limites que l'API) ; liste vide si le brouillon est valable. */
export function taskProblems(d: TaskDraft): string[] {
  const out: string[] = [];
  const title = d.title.trim();
  if (title.length < 3) out.push("Donnez un titre d'au moins 3 caractères.");
  if (title.length > LIMITS.title) out.push(`Titre : ${LIMITS.title} caractères au plus.`);
  if (d.description.trim().length > LIMITS.description) out.push(`Description : ${LIMITS.description} caractères au plus.`);
  if (!d.assignee_id) out.push("Choisissez la personne.");
  return out;
}

export function workflowProblems(d: WorkflowDraft): string[] {
  const out: string[] = [];
  if (d.title.trim().length < 3) out.push("Donnez un titre d'au moins 3 caractères au circuit.");
  if (d.steps.length < 2) out.push("Un circuit compte au moins 2 étapes.");
  if (d.steps.length > LIMITS.steps) out.push(`${LIMITS.steps} étapes au plus.`);
  d.steps.forEach((s, i) => {
    if (s.title.trim().length < 3) out.push(`Étape ${i + 1} : titre d'au moins 3 caractères.`);
    if (!s.assignee_id) out.push(`Étape ${i + 1} : choisissez la personne.`);
  });
  return out;
}

export function cleanTask(d: TaskDraft) {
  return {
    ...d,
    title: d.title.trim(),
    description: d.description.trim(),
    due_date: d.due_date || null,
  };
}

export function cleanWorkflow(d: WorkflowDraft) {
  return {
    title: d.title.trim(),
    description: d.description.trim(),
    template: d.template,
    document_id: d.document_id,
    message_id: d.message_id,
    steps: d.steps.map((s) => ({
      kind: s.kind,
      title: s.title.trim(),
      assignee_id: s.assignee_id,
      due_date: s.due_date || null,
    })),
  };
}

/** Phrase du fil d'activité : « Bob a terminé la tâche », « Carla a demandé des corrections »… */
export function eventText(e: TaskEvent, people: Map<string, string> = new Map()): string {
  const who = e.actor?.name ?? "Ragoria";
  const etat = e.data.etat as string | undefined;
  switch (e.kind) {
    case "creation":
      return e.task_id ? `${who} a créé la tâche` : `${who} a lancé le circuit`;
    case "commentaire":
      return `${who} a commenté`;
    case "affectation": {
      const to = people.get(String(e.data.a ?? ""));
      return to ? `${who} a confié la tâche à ${to}` : `${who} a changé la personne affectée`;
    }
    case "echeance":
      return e.data.echeance ? `${who} a fixé l'échéance au ${frenchDate(String(e.data.echeance))}` : `${who} a retiré l'échéance`;
    case "decision":
      return `${who} : ${DECISION_LABEL[(e.data.decision as Decision) ?? "approuve"].toLowerCase()}`;
    case "statut":
      if (e.data.corrections) return `L'étape « ${e.task_title ?? ""} » est rouverte pour corrections`;
      if (etat === "a_faire" && !e.data.avant) return `L'étape « ${e.task_title ?? ""} » commence`;
      return `${who} : ${STATUS_LABEL[(etat as TaskStatus) ?? "a_faire"].toLowerCase()}`;
    case "circuit":
      return `Circuit ${WORKFLOW_LABEL[(etat as WorkflowStatus) ?? "en_cours"].toLowerCase()}`;
    default:
      return `${who} a modifié la tâche`;
  }
}

export function frenchDate(iso: string): string {
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(y!, m! - 1, d!).toLocaleDateString("fr-FR", { day: "numeric", month: "long", year: "numeric" });
}

export function initials(name: string | undefined | null): string {
  return (name ?? "?")
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((w) => w[0]!.toUpperCase())
    .join("");
}
