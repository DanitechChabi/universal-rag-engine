// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Panneau latéral modal (feuille du bas sur téléphone) : <dialog> natif — focus piégé, Échap —
// et fermeture animée. Même habillage que l'éditeur d'agent (styles « agent-editor »).
import { useEffect, useRef, useState, type ReactNode } from "react";
import { IconX } from "./icons";

export function usePanelClose(onClose: () => void, guard?: () => boolean) {
  const [closing, setClosing] = useState(false);
  function requestClose(force = false) {
    if (!force && guard && !guard()) return;
    const reduced = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    if (reduced) return onClose();
    setClosing(true);
    window.setTimeout(onClose, 200);
  }
  return { closing, requestClose };
}

export function Panel({
  title,
  subtitle,
  icon,
  label,
  className = "",
  closing,
  onRequestClose,
  children,
  foot,
}: {
  title: ReactNode;
  subtitle?: ReactNode;
  icon?: ReactNode;
  label: string;
  className?: string;
  closing: boolean;
  onRequestClose: () => void;
  children: ReactNode;
  foot?: ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const d = ref.current;
    if (d && !d.open) d.showModal();
  }, []);
  return (
    <dialog
      ref={ref}
      className={`agent-editor ${className} ${closing ? "is-closing" : ""}`}
      aria-label={label}
      onCancel={(e) => {
        if (e.target !== ref.current) return; // Échap dans un panneau ouvert par-dessus : lui seul se ferme
        e.preventDefault();
        onRequestClose();
      }}
      onClick={(e) => e.target === ref.current && onRequestClose()}
    >
      <div className="agent-editor-panel">
        <header className="agent-editor-head">
          <div className="panel-title">
            {icon}
            <div>
              <h2>{title}</h2>
              {subtitle && <p className="muted small">{subtitle}</p>}
            </div>
          </div>
          <button type="button" className="icon-btn" onClick={onRequestClose} aria-label="Fermer" title="Fermer">
            <IconX />
          </button>
        </header>
        <div className="agent-editor-body">{children}</div>
        {foot && <footer className="agent-editor-foot">{foot}</footer>}
      </div>
    </dialog>
  );
}
