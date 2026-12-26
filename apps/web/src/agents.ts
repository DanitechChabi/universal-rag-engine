// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Agents IA personnalisés et espaces (ADR-0060) : types partagés et logique d'affichage, sans rendu.
import { api } from "./api";

export type Visibility = "private" | "shared" | "organization";
export type SpaceKind = "general" | "equipe" | "client" | "projet" | "personnel";

export type AgentScope = {
  spaces: { id: string; name: string; kind: SpaceKind }[];
  sources: { id: string; name: string }[];
};

export type AgentGrant = { principal_type: "user" | "group"; principal_id: string; name?: string | null };

export type Agent = {
  id: string;
  name: string;
  description: string;
  icon: string;
  color: string;
  default_task: string;
  starters: string[];
  web: boolean;
  model_id: string | null;
  visibility: Visibility;
  template: string | null;
  owner: { id: string; name: string | null } | null;
  mine: boolean;
  can_edit: boolean;
  scope: AgentScope;
  instructions?: string;
  grants?: AgentGrant[];
  updated_at: string;
};

/** Pastille d'agent renvoyée avec une conversation (id, nom, icône, couleur). */
export type AgentChip = { id: string; name: string; icon: string; color: string };

export type AgentTemplate = {
  key: string;
  name: string;
  icon: string;
  color: string;
  description: string;
  default_task: string;
  instructions: string;
  starters: string[];
};

export type MySpace = {
  id: string;
  name: string;
  kind: SpaceKind;
  description: string | null;
  sources: number;
  member: boolean;
};

/** Corps envoyé à POST /agents et PUT /agents/{id}. */
export type AgentDraft = {
  name: string;
  description: string;
  icon: string;
  color: string;
  instructions: string;
  default_task: string;
  starters: string[];
  web: boolean;
  model_id: string | null;
  visibility: Visibility;
  template: string | null;
  scope: { space_ids: string[]; source_ids: string[] };
  grants: { principal_type: "user" | "group"; principal_id: string }[];
};

export const COLORS = ["or", "bleu", "vert", "rouge", "violet", "turquoise", "orange", "ardoise"] as const;
export const ICON_KEYS = [
  "sparkle", "balance", "people", "shield", "stamp", "archive", "bank", "pen",
  "chart", "book", "briefcase", "chat", "lightbulb", "globe", "heart", "gear",
] as const;
export const LIMITS = { name: 80, description: 300, instructions: 4000, starters: 4, starter: 200 } as const;

export const agentsQuery = {
  queryKey: ["agents"],
  queryFn: () => api<{ items: Agent[]; can_share: boolean }>("/agents"),
};
export const templatesQuery = {
  queryKey: ["agent-templates"],
  queryFn: () => api<{ items: AgentTemplate[] }>("/agents/templates"),
  staleTime: 3_600_000,
};
export const mySpacesQuery = {
  queryKey: ["my-spaces"],
  queryFn: () => api<{ items: MySpace[] }>("/me/spaces"),
  staleTime: 60_000,
};

/** « Mes agents » (créés par moi) et « Partagés avec moi » (tous les autres que je vois). */
export function groupAgents(items: Agent[]): { mine: Agent[]; shared: Agent[] } {
  return { mine: items.filter((x) => x.mine), shared: items.filter((x) => !x.mine) };
}

/** Résumé du périmètre : « Tous vos documents », un nom, ou « n espaces et m sources ». */
export function scopeLabel(scope: AgentScope): string {
  const names = [...scope.spaces.map((s) => s.name), ...scope.sources.map((s) => s.name)].filter(Boolean);
  const total = scope.spaces.length + scope.sources.length;
  if (total === 0) return "Tous vos documents";
  if (total === 1) return names[0] ?? "1 espace";
  const parts: string[] = [];
  if (scope.spaces.length) parts.push(scope.spaces.length > 1 ? `${scope.spaces.length} espaces` : "1 espace");
  if (scope.sources.length) parts.push(scope.sources.length > 1 ? `${scope.sources.length} sources` : "1 source");
  return parts.join(" et ");
}

/**
 * Espaces proposés dans la puce « Dans : » de l'assistant. Un agent limité à des espaces ne propose
 * que ceux-là (parmi les miens) ; limité à des sources, ou sans périmètre, il propose tous mes espaces.
 * Le serveur croise de toute façon les deux et annonce un périmètre vide.
 */
export function pickableSpaces(spaces: MySpace[], agentScope: AgentScope | null): MySpace[] {
  const mine = spaces.filter((s) => s.member || s.kind !== "personnel");
  if (!agentScope || agentScope.spaces.length === 0 || agentScope.sources.length > 0) return mine;
  const allowed = new Set(agentScope.spaces.map((s) => s.id));
  return mine.filter((s) => allowed.has(s.id));
}

/** Brouillon d'un nouvel agent : vide, ou prérempli depuis un modèle. */
export function draftFrom(template?: AgentTemplate | null): AgentDraft {
  return {
    name: template?.name ?? "",
    description: template?.description ?? "",
    icon: template?.icon ?? "sparkle",
    color: template?.color ?? "or",
    instructions: template?.instructions ?? "",
    default_task: template?.default_task ?? "question",
    starters: [...(template?.starters ?? [])],
    web: false,
    model_id: null,
    visibility: "private",
    template: template?.key ?? null,
    scope: { space_ids: [], source_ids: [] },
    grants: [],
  };
}

/** Brouillon de modification d'un agent existant. */
export function draftOf(agent: Agent): AgentDraft {
  return {
    name: agent.name,
    description: agent.description,
    icon: agent.icon,
    color: agent.color,
    instructions: agent.instructions ?? "",
    default_task: agent.default_task,
    starters: [...agent.starters],
    web: agent.web,
    model_id: agent.model_id,
    visibility: agent.visibility,
    template: agent.template,
    scope: { space_ids: agent.scope.spaces.map((s) => s.id), source_ids: agent.scope.sources.map((s) => s.id) },
    grants: (agent.grants ?? []).map((g) => ({ principal_type: g.principal_type, principal_id: g.principal_id })),
  };
}

/** Agent proposé à partir d'une phrase (ADR-0104) : tout reste modifiable avant d'être créé. */
export type PreparedAgent = {
  draft: Pick<AgentDraft, "name" | "description" | "icon" | "color" | "instructions" | "default_task" | "starters" | "template">;
  proofs: { question: string; document_id: string; title: string }[];
  missing: string[];
  by_ai: boolean;
};

export const NEED = { min: 8, max: 600 } as const;

/** La proposition remplit le brouillon ; ce que la personne a déjà choisi (périmètre, partage) reste. */
export function applyPrepared(draft: AgentDraft, prepared: PreparedAgent): AgentDraft {
  return { ...draft, ...prepared.draft, starters: prepared.draft.starters.slice(0, LIMITS.starters) };
}

/** Questions gardées dans le brouillon, avec le document qui en parle. */
export function provenStarters(draft: AgentDraft, prepared: PreparedAgent): PreparedAgent["proofs"] {
  return prepared.proofs.filter((x) => draft.starters.includes(x.question));
}

/** « a », « a et b », « a, b et c ». */
export function listing(items: string[]): string {
  return items.length < 2 ? (items[0] ?? "") : `${items.slice(0, -1).join(", ")} et ${items[items.length - 1]}`;
}

/** Problèmes bloquants avant l'envoi (mêmes limites que l'API) ; liste vide si le brouillon est valable. */
export function draftProblems(d: AgentDraft): string[] {
  const out: string[] = [];
  const name = d.name.trim();
  if (name.length < 2) out.push("Donnez un nom d'au moins 2 caractères.");
  if (name.length > LIMITS.name) out.push(`Nom : ${LIMITS.name} caractères au plus.`);
  if (d.description.trim().length > LIMITS.description) out.push(`Description : ${LIMITS.description} caractères au plus.`);
  if (d.instructions.trim().length > LIMITS.instructions) out.push(`Consignes : ${LIMITS.instructions} caractères au plus.`);
  if (d.starters.filter((s) => s.trim()).length > LIMITS.starters) out.push(`${LIMITS.starters} questions de départ au plus.`);
  if (d.starters.some((s) => s.trim().length > LIMITS.starter)) out.push(`Question de départ : ${LIMITS.starter} caractères au plus.`);
  if (d.visibility === "shared" && d.grants.length === 0) out.push("Choisissez au moins une personne ou un groupe.");
  return out;
}

/** Brouillon nettoyé pour l'API : espaces retirés, amorces vides ôtées, personnes seulement si partagé. */
export function cleanDraft(d: AgentDraft): AgentDraft {
  return {
    ...d,
    name: d.name.trim(),
    description: d.description.trim(),
    instructions: d.instructions.trim(),
    starters: d.starters.map((s) => s.trim()).filter(Boolean),
    grants: d.visibility === "shared" ? d.grants : [],
  };
}
