// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Pastille d'un agent (ADR-0060) : son icône sur sa couleur. La couleur vient d'une liste fermée (classes .tint-*).
import { AGENT_ICONS, IconSparkle } from "./icons";

export function AgentAvatar({ icon, color, size = "md", title }: { icon: string; color: string; size?: "xs" | "sm" | "md" | "lg" | "xl"; title?: string }) {
  const Icon = AGENT_ICONS[icon] ?? IconSparkle;
  return (
    <span className={`agent-avatar agent-avatar-${size} tint-${color}`} aria-hidden={title ? undefined : true} title={title}>
      <Icon />
    </span>
  );
}
