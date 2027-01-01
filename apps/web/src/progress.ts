// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
/**
 * Progression d'une réponse (ADR-0080) : la phrase montrée pendant l'attente dit l'étape réellement en
 * cours, telle que le serveur l'annonce (événement « progression ») ou que le flux la montre (texte
 * qui arrive, recherche web). Aucune étape n'est simulée.
 */

import { t } from "./i18n";

export type ProgressStep = {
  etape: "reformulation" | "recherche" | "comparaison" | "lecture" | "reflexion" | "relecture" | WorkshopStep;
  passages?: number;
  documents?: string[];
  /** Exemples d'Internet (ADR-0100) : requêtes envoyées, puis sites trouvés. */
  requetes?: string[];
  trouves?: string[];
  /** IA occupée : secondes avant que la question reparte seule (ADR-0110). */
  secondes?: number;
};
/** Étapes de l'atelier de code (ADR-0100) : montrées même quand le début de la réponse est déjà écrit. */
type WorkshopStep = "photos" | "redaction" | "page" | "exemples" | "style" | "script" | "modification" | "attente" | "controle" | "correction";
const WORKSHOP: readonly string[] = ["photos", "redaction", "page", "style", "script", "modification", "attente", "controle", "correction"] satisfies WorkshopStep[];

export type StageInput = {
  progress?: ProgressStep | null;
  writing: boolean;
  webPhase?: "searching" | "answer";
  webQuery?: { text: string; asked: boolean } | null;
};

export type Stage = {
  kind: ProgressStep["etape"] | "web" | "web-lecture" | "redaction";
  label: string;
  /** Documents en cours de lecture, montrés l'un après l'autre sous la phrase. */
  documents: string[];
  /** Secondes restantes, montrées à part : la phrase ne bouge pas et n'est lue qu'une fois à voix haute. */
  countdown?: number;
};

const STAGE_TEXT = { ...t.assistant.stage, web: t.assistant.webSearching };

export function stageOf({ progress, writing, webPhase, webQuery }: StageInput): Stage {
  if (progress && WORKSHOP.includes(progress.etape)) {
    const step = progress.etape as Exclude<WorkshopStep, "exemples">;
    if (step === "attente" && progress.secondes) return { kind: step, label: STAGE_TEXT.depart, documents: [], countdown: progress.secondes };
    return { kind: step, label: STAGE_TEXT.workshop[step], documents: [] };
  }
  if (writing) return { kind: "redaction", label: STAGE_TEXT.redaction, documents: [] };
  if (webPhase === "searching")
    return { kind: "web", label: STAGE_TEXT.web(webQuery?.text ?? null, webQuery?.asked ?? false), documents: [] };
  if (webPhase === "answer") return { kind: "web-lecture", label: STAGE_TEXT.webLecture, documents: [] };
  switch (progress?.etape) {
    case "reformulation":
      return { kind: "reformulation", label: STAGE_TEXT.reformulation, documents: [] };
    case "recherche":
      return { kind: "recherche", label: STAGE_TEXT.recherche, documents: [] };
    case "comparaison":
      return { kind: "comparaison", label: STAGE_TEXT.comparaison, documents: [] };
    case "lecture": {
      const n = progress.passages ?? 0;
      return { kind: n ? "lecture" : "reflexion", label: STAGE_TEXT.lecture(n), documents: n ? (progress.documents ?? []).slice(0, 3) : [] };
    }
    case "exemples":
      return { kind: "web", label: STAGE_TEXT.exemples(progress.requetes ?? []), documents: progress.trouves ?? [] };
    case "relecture":
      return { kind: "relecture", label: STAGE_TEXT.relecture, documents: [] };
    case "reflexion":
      return { kind: "reflexion", label: STAGE_TEXT.reflexion, documents: [] };
    default:
      return { kind: "attente", label: STAGE_TEXT.attente, documents: [] };
  }
}
