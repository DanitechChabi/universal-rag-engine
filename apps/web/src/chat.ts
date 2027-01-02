// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
import type { MaskReport } from "./components/Masking";
import type { SiteDraft } from "./site";
import type { CalcSummary } from "./calcul";
import type { QuotaIA } from "./quota";
import type { ProgressStep } from "./progress";
// Flux de réponse (SSE sur POST) : lu avec fetch, annulable (ADR-0023).
import { raw } from "./api";

export type Citation = {
  rank: number;
  document_id: string;
  title: string | null;
  pages: string | null;
  excerpt: string | null;
  accessible?: boolean;
  inferred?: boolean;
  warning?: string | null;
  // Autres documents contenant le même passage (ADR-0083) : relus avec les droits du lecteur.
  also_in?: { document_id: string; title: string }[];
  source?: string | null;
  version?: string | null;
  modified?: string | null;
  web?: boolean; // source web (ADR-0056) : page publique, pas de document à ouvrir
  url?: string;
  // Versions de contenu du document (ADR-0061) : plus d'une → « Comparer avec la version précédente ».
  versions?: number;
  // Comparaison de versions : extrait tiré de la version antérieure ou de la version actuelle.
  version_tag?: "ancienne" | "actuelle";
  page_image?: boolean; // la page citée peut être montrée en image (ADR-0133)
};

/** Recherche approfondie (ADR-0061) : plan, puis une recherche par angle. */
export type DeepStep =
  | { phase: "plan"; questions: string[] }
  | { phase: "recherche"; index: number; total: number; question: string; trouves: number }
  | { phase: "redaction" };

export type VersionRef = { id: string; label: string; date: string };
/** Relevé des changements entre deux versions d'un document, établi par le serveur (ADR-0061). */
export type VersionsSummary = {
  type: "versions";
  document: { id: string; title: string };
  ancienne: VersionRef | null;
  actuelle: VersionRef;
  ajouts: number;
  retraits: number;
  modifications: number;
  changements: { type: "ajout" | "retrait" | "modification"; avant: string; apres: string }[];
  tronque?: boolean;
};
export type DeepSummary = { type: "approfondie"; questions: { question: string; trouves: number }[] };
/** Production (ADR-0086) : forme demandée, d'où le fichier proposé sous la réponse. */
export type LivrableSummary = {
  type: "livrable";
  forme: string;
  // Atelier de code (ADR-0100).
  origine?: Origin;
  requetes?: string[];
  exemples?: Example[];
  /** Pourquoi la recherche d'exemples n'a rien rapporté (quota du jour…), écrit par le service. */
  sans_exemple?: string;
  /** Défauts que le contrôle a vus et que la correction n'a pas levés. */
  defauts?: CodeDefect[];
  corriges?: number;
  modifies?: string[];
  sans_document?: boolean;
  /** Site écrit à partir de la description de la personne (ADR-0111). */
  site?: { description?: SiteDraft };
};
/** Origine des informations d'un site : éléments tirés des documents, à vérifier, sans information, à compléter. */
export type Origin = {
  sourcees: number;
  a_verifier: number;
  libres: number;
  a_completer: number;
  /** Informations écrites par la personne elle-même dans les champs du site. */
  saisies?: number;
};
/** Page d'Internet consultée pour la technique ; ``repris`` : le code s'en sert et la cite. */
export type Example = { titre: string; url: string; site: string; repris?: boolean };
export type CodeDefect = { fichier: string; message: string; ligne?: number };
/** « Comprendre un papier » (ADR-0090) : documents dont le relevé s'affiche sous l'explication. */
export type PaperSummary = { type: "papier"; documents: string[] };
/** Réponse de connaissance générale (ADR-0089) : les documents n'en parlaient pas. */
export type GeneralSummary = { type: "generale" };
/** Réponse qu'aucun passage ne confirme (ADR-0103) : l'écran le dit. */
export type UnprovenSummary = { type: "sans_source" };
export type Analysis = VersionsSummary | DeepSummary | LivrableSummary | PaperSummary | GeneralSummary | CalcSummary | UnprovenSummary;

/**
 * Lien d'ouverture d'un document cité, à la page de l'extrait quand elle est connue : le fragment
 * standard `#page=N` est suivi par les lecteurs PDF des navigateurs et ignoré par les autres formats.
 */
export function openHref(base: string, documentId: string, pages: string | null | undefined): string {
  const page = /\d+/.exec(pages ?? "")?.[0];
  return `${base}/documents/${documentId}/open${page && Number(page) > 0 ? `#page=${Number(page)}` : ""}`;
}

export type ModelInfo = { id: string; name: string; locality: "local" | "external" } | null;

export type ChatEvent =
  | { name: "meta"; data: { message_id: string; conversation_id: string; model: ModelInfo; question_reformulee?: string | null; reprise?: boolean; periodes?: string[]; web?: boolean; discussion?: boolean; livrable?: string } }
  | { name: "sources"; data: { candidates: number } }
  | { name: "token"; data: { text: string } }
  | { name: "citations"; data: { items: Citation[] } }
  | { name: "done"; data: { insufficient: boolean; answer: string; reponse_incomplete?: boolean; conversation?: boolean; documents_non_lus?: number; documents_a_affiner?: number; web?: string; generale?: boolean; quota_ia?: QuotaIA; masque_ia?: MaskReport; analyse?: Analysis } }
  | { name: "error"; data: { code: string; detail: string; message?: string; quota_ia?: QuotaIA } }
  // Avis avant la réponse (ADR-0060) : agent devenu indisponible, périmètre vide…
  | { name: "notice"; data: { code: string; message: string } }
  // Recherche web (ADR-0056) : « recherche » remplace la réponse sur les documents, insuffisante.
  | { name: "web"; data: { etape: "recherche" | "reponse" | "indisponible" | "aucun_resultat"; model?: ModelInfo; detail?: string; requete?: string; demandee?: boolean } }
  // Analyses avancées (ADR-0061)
  | { name: "etape"; data: DeepStep }
  // Progression (ADR-0080) : étape réellement en cours pendant l'attente.
  | { name: "progression"; data: ProgressStep }
  | { name: "versions"; data: VersionsSummary }
  // Opérations refaites par le serveur, au fur et à mesure (ADR-0103).
  | { name: "calcul"; data: CalcSummary }
  // Réponse générale annoncée avant son premier mot (ADR-0089).
  | { name: "generale"; data: Record<string, never> };

export function parseSse(buffer: string): { events: ChatEvent[]; rest: string } {
  const events: ChatEvent[] = [];
  const parts = buffer.split("\n\n");
  const rest = parts.pop() ?? "";
  for (const part of parts) {
    let name = "message";
    const data: string[] = [];
    for (const line of part.split("\n")) {
      if (line.startsWith("event:")) name = line.slice(6).trim();
      else if (line.startsWith("data:")) data.push(line.slice(5).trimStart());
    }
    if (data.length) events.push({ name, data: JSON.parse(data.join("\n")) } as ChatEvent);
  }
  return { events, rest };
}

export async function streamChat(
  question: string,
  conversationId: string | null,
  signal: AbortSignal,
  onEvent: (e: ChatEvent) => void,
  modelId: string | null = null,
  task: string | null = null,
  documentIds: string[] = [],
  web = false,
  scope: { agentId?: string | null; spaceIds?: string[]; examples?: boolean } = {},
): Promise<void> {
  const response = await raw("/chat", {
    method: "POST",
    body: JSON.stringify({
      question,
      conversation_id: conversationId,
      model_id: modelId,
      ...(task ? { task } : {}),
      ...(web ? { web: true } : {}),
      ...(scope.examples ? { examples: true } : {}),
      ...(scope.agentId ? { agent_id: scope.agentId } : {}),
      ...(documentIds.length || scope.spaceIds?.length
        ? {
            filters: {
              ...(documentIds.length ? { document_ids: documentIds } : {}),
              ...(scope.spaceIds?.length ? { space_ids: scope.spaceIds } : {}),
            },
          }
        : {}),
    }),
    signal,
  });
  const reader = response.body!.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    const parsed = parseSse(buffer + value);
    buffer = parsed.rest;
    parsed.events.forEach(onEvent);
  }
  if (buffer.trim()) parseSse(buffer + "\n\n").events.forEach(onEvent);
}

/** Découpe une réponse en texte et références [n] (jamais de HTML interprété). */
export function splitCitations(text: string): Array<string | number> {
  const out: Array<string | number> = [];
  let last = 0;
  for (const m of text.matchAll(/\[(\d{1,3})\]/g)) {
    if (m.index! > last) out.push(text.slice(last, m.index));
    out.push(Number(m[1]));
    last = m.index! + m[0].length;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}
