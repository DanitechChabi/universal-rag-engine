// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
import { t } from "../i18n";
import { useId, useState } from "react";

const TONE: Record<string, string> = {
  indexed: "badge-ok",
  active: "badge-ok",
  complete: "badge-ok",
  indexed_with_warning: "badge-warn",
  pending: "badge-accent",
  processing: "badge-accent",
  uncertain: "badge-warn",
  disabled: "",
  failed: "badge-danger",
  error: "badge-danger",
  halted: "badge-warn",
  excluded: "",
};

export function Status({ value, part }: { value: string; part?: number | null }) {
  // En attente / en cours : point pulsé, pour qu'un traitement se voie d'un coup d'œil dans les listes.
  const live = value === "pending" || value === "processing";
  return (
    <span className={`badge ${TONE[value] ?? ""} ${live ? "badge-live" : ""}`}>
      {live && <span className="dot" aria-hidden />}
      {t.status[value] ?? value}
      {live && part ? ` ${Math.round(part * 100)} %` : ""}
    </span>
  );
}

export function formatDate(value: string | null | undefined, withTime = false): string {
  if (!value) return "—";
  return new Date(value).toLocaleString("fr-FR", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    ...(withTime ? { hour: "2-digit", minute: "2-digit" } : {}),
  });
}

/**
 * « Qu'est-ce que ça change ? » (prise en main) : un ⓘ discret à côté d'un réglage délicat. Plutôt
 * qu'une définition, il montre côte à côte ce que vivent les gens réglage activé, puis désactivé.
 * Placé dans un <label> : les clics sur l'aide ne cochent ni ne décochent la case.
 */
export function Why({ on, off }: { on: string; off: string }) {
  const [open, setOpen] = useState(false);
  const id = useId();
  const stop = (e: { preventDefault: () => void; stopPropagation: () => void }) => {
    e.preventDefault();
    e.stopPropagation();
  };
  return (
    <span className="why">
      <button
        type="button"
        className="why-btn"
        aria-expanded={open}
        aria-controls={id}
        aria-label="Qu'est-ce que ça change ?"
        title="Qu'est-ce que ça change ?"
        onClick={(e) => {
          stop(e);
          setOpen((v) => !v);
        }}
      >
        i
      </button>
      {open && (
        <span id={id} className="why-panel" role="note" onClick={stop}>
          <span className="why-row">
            <b>Activé</b>
            <span>{on}</span>
          </span>
          <span className="why-row">
            <b>Désactivé</b>
            <span>{off}</span>
          </span>
        </span>
      )}
    </span>
  );
}

/** Données qui n'ont pas pu être chargées : message clair et bouton pour réessayer (jamais un écran vide
 *  ni un « Chargement… » qui ne finit pas). */
export function LoadError({ onRetry, text }: { onRetry: () => void; text?: string }) {
  return (
    <div className="alert alert-error load-error" role="alert">
      <span>{text ?? t.errors.loadFailed}</span>
      <button className="btn small" type="button" onClick={onRetry}>
        {t.errors.retry}
      </button>
    </div>
  );
}
