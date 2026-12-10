// Modes de réponse de l'assistant (§8.5, ADR-0058, ADR-0061) : partagés par l'assistant et l'éditeur d'agents.
import type { ReactNode } from "react";
import { IconChat, IconClock, IconCompare, IconDeep, IconHistory, IconLayers, IconQuestion, IconSplit, IconTable } from "./icons";

export const MODES = [
  "question",
  "discussion",
  "approfondie",
  "synthese",
  "comparaison",
  "contradictions",
  "chronologie",
  "extraction",
] as const;
export type Mode = (typeof MODES)[number];
// « versions » n'est pas un mode à choisir : il porte sur un document précis (sources, « Pour aller plus loin »).
export type Task = Mode | "versions";
export const MODE_ICONS: Record<Task, ReactNode> = {
  question: <IconQuestion />,
  discussion: <IconChat />,
  approfondie: <IconDeep />,
  synthese: <IconLayers />,
  comparaison: <IconCompare />,
  contradictions: <IconSplit />,
  chronologie: <IconClock />,
  extraction: <IconTable />,
  versions: <IconHistory />,
};
export const isMode = (x: string | null | undefined): x is Mode => !!x && (MODES as readonly string[]).includes(x);
