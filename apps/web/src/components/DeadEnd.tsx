// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Adresse inconnue ou page réservée : dire ce qui se passe, proposer la page la plus proche, toujours une sortie.
import { useEffect } from "react";
import { Link, useLocation } from "react-router";
import { useAuth } from "../auth";
import { t } from "../i18n";
import { closestPage } from "../pages";

const e = t.errors;

export function DeadEnd({ forbidden = false }: { forbidden?: boolean }) {
  const { can } = useAuth();
  const { pathname } = useLocation();
  const near = forbidden ? null : closestPage(pathname, can);
  const title = forbidden ? e.forbidden : e.notFound;
  useEffect(() => {
    const before = document.title;
    document.title = `${title.replace(/\.$/, "")} · Ragoria`;
    return () => {
      document.title = before;
    };
  }, [title]);
  return (
    <div className="dead-end">
      <h1>{title}</h1>
      <p className="muted">{forbidden ? e.forbiddenHint : e.notFoundHint}</p>
      {near && near.to !== "/" && (
        <div className="dead-end-near">
          <span className="small muted">{e.closest}</span>
          <Link to={near.to}>{near.label}</Link>
        </div>
      )}
      <Link className="btn btn-primary" to="/">
        {e.home}
      </Link>
    </div>
  );
}
