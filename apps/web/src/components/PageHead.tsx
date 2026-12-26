// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
import type { ReactNode } from "react";

/** En-tête commun à toutes les pages : titre au filet d'or, une phrase qui dit à quoi sert l'écran, actions à droite. */
export function PageHead({ title, intro, children }: { title: string; intro?: ReactNode; children?: ReactNode }) {
  return (
    <header className="page-head">
      <div className="page-head-text">
        <h1>{title}</h1>
        {intro && <p className="page-intro">{intro}</p>}
      </div>
      {children && <div className="page-head-actions">{children}</div>}
    </header>
  );
}
