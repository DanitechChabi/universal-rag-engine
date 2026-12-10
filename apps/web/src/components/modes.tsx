// Modes de réponse de l'assistant (§8.5, ADR-0058) : partagés par l'assistant et l'éditeur d'agents.
import type { ReactNode } from "react";
import { IconChat, IconClock, IconCompare, IconLayers, IconQuestion, IconTable } from "./icons";

export const MODES = ["question", "discussion", "synthese", "comparaison", "chronologie", "extraction"] as const;
export type Mode = (typeof MODES)[number];
export const MODE_ICONS: Record<Mode, ReactNode> = {
  question: <IconQuestion />,
  discussion: <IconChat />,
  synthese: <IconLayers />,
  comparaison: <IconCompare />,
  chronologie: <IconClock />,
  extraction: <IconTable />,
};
export const isMode = (x: string | null | undefined): x is Mode => !!x && (MODES as readonly string[]).includes(x);
