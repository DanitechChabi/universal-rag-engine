// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Modes de réponse de l'assistant (§8.5, ADR-0058, ADR-0061) : partagés par l'assistant et l'éditeur d'agents.
import type { ReactNode } from "react";
import {
  IconChat, IconClock, IconCode, IconCompare, IconDeep, IconHistory, IconLayers, IconPaper, IconPen, IconQuestion, IconSheet, IconSlides,
  IconSplit, IconTable, IconWebPage,
} from "./icons";

export const MODES = [
  "question",
  "discussion",
  "papier",
  "approfondie",
  "synthese",
  "comparaison",
  "contradictions",
  "chronologie",
  "extraction",
] as const;
// Productions (ADR-0086) : Ragoria rédige, prépare un classeur, une présentation, une page web ou du code ;
// le fichier se télécharge sous la réponse. Proposées dans l'assistant, pas comme mode par défaut d'un agent.
export const PRODUCTIONS = ["redaction", "tableur", "presentation", "site", "code"] as const;
export type Production = (typeof PRODUCTIONS)[number];
export const isProduction = (x: string | null | undefined): x is Production =>
  !!x && (PRODUCTIONS as readonly string[]).includes(x);
/** Fichiers proposés sous une production : format demandé au serveur et libellé (i18n assistant.files). */
export const PRODUCTION_FILES: Record<Production, readonly ("docx" | "xlsx" | "pptx" | "html" | "html-relecture" | "zip")[]> = {
  redaction: ["docx"],
  tableur: ["xlsx"],
  presentation: ["pptx"],
  site: ["html", "html-relecture"],
  code: ["zip"],
};
type Download = { format: string; label: string };
/** Fichiers à proposer : format demandé au serveur, et libellé. Un site codé (ADR-0100) se télécharge d'abord en
 * dossier complet ; un site décrit par la personne (ADR-0111) n'a pas de version de relecture, faute de sources. */
export const productionFiles = (livrable: Production, coded: boolean, described = false): Download[] => {
  if (livrable !== "site" || !coded) return PRODUCTION_FILES[livrable].map((x) => ({ format: x, label: x }));
  const folder = { format: "zip", label: "site" };
  if (described) return [folder, { format: "html", label: "html-site" }];
  return [folder, { format: "html", label: "html" }, { format: "html-relecture", label: "html-relecture" }];
};
export type Mode = (typeof MODES)[number] | Production;
// « versions » n'est pas un mode à choisir : il porte sur un document précis (sources, « Pour aller plus loin »).
export type Task = Mode | "versions";
export const MODE_ICONS: Record<Task, ReactNode> = {
  question: <IconQuestion />,
  discussion: <IconChat />,
  papier: <IconPaper />,
  approfondie: <IconDeep />,
  synthese: <IconLayers />,
  comparaison: <IconCompare />,
  contradictions: <IconSplit />,
  chronologie: <IconClock />,
  extraction: <IconTable />,
  versions: <IconHistory />,
  redaction: <IconPen />,
  tableur: <IconSheet />,
  presentation: <IconSlides />,
  site: <IconWebPage />,
  code: <IconCode />,
};
export const isMode = (x: string | null | undefined): x is Mode =>
  !!x && ((MODES as readonly string[]).includes(x) || isProduction(x));
/** Modes qu'un agent peut avoir par défaut : ni production, ni « Comprendre un papier » (il faut un papier). */
export const AGENT_MODES = MODES.filter((m) => m !== "papier") as Exclude<(typeof MODES)[number], "papier">[];
export const isAgentMode = (x: string | null | undefined): x is (typeof AGENT_MODES)[number] =>
  !!x && (AGENT_MODES as readonly string[]).includes(x);
