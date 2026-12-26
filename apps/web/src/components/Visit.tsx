// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Visite de l'administration (ADR-0115) : une phrase par écran, le suivant à portée de main, la sortie toujours visible.
import { useEffect, useRef, useState } from "react";
import { Link, useLocation } from "react-router";
import { t } from "../i18n";
import { VISIT_KEPT } from "../visite";
import { IconChevron } from "./icons";

const v = t.visit;

/** Le fil de la visite : dans l'ordre où l'on met Ragoria en place. */
export const STOPS: { id: keyof typeof v.stops & string; to: string }[] = [
  { id: "dashboard", to: "/tableau-de-bord" },
  { id: "sources", to: "/connecteurs" },
  { id: "links", to: "/administration?onglet=correspondances" },
  { id: "documents", to: "/documents" },
  { id: "people", to: "/administration?onglet=utilisateurs" },
  { id: "spaces", to: "/administration?onglet=espaces" },
  { id: "ai", to: "/administration?onglet=ia" },
  { id: "backups", to: "/administration?onglet=sauvegardes" },
  { id: "audit", to: "/journal" },
];

/** Étape de l'écran affiché ; -1 pour un écran sans étape (Renommage, Licence…). */
export function stopAt(pathname: string, search: string): number {
  const tab = pathname === "/administration" ? `?onglet=${new URLSearchParams(search).get("onglet") ?? "utilisateurs"}` : "";
  return STOPS.findIndex((s) => s.to === pathname + tab);
}

export function VisitBar() {
  const { pathname, search } = useLocation();
  const at = stopAt(pathname, search);
  const last = useRef(-1);
  if (at >= 0) last.current = at; // un détour hors du fil, et l'on reprend où l'on en était
  const next = STOPS[last.current + 1];
  const [kept, setKept] = useState(0);
  useEffect(() => {
    const show = () => setKept(Date.now());
    window.addEventListener(VISIT_KEPT, show);
    return () => window.removeEventListener(VISIT_KEPT, show);
  }, []);
  useEffect(() => {
    if (!kept) return;
    const timer = setTimeout(() => setKept(0), 3500);
    return () => clearTimeout(timer);
  }, [kept]);
  return (
    <>
      <section className="visit-bar" aria-label={v.label}>
        <div className="visit-text">
          <span className="visit-label">
            <strong>{v.short}</strong> · {v.fictive}
          </span>
          <p>{at >= 0 ? v.stops[STOPS[at]!.id]![1] : v.default}</p>
        </div>
        <div className="visit-actions">
          {next ? (
            <Link className="btn btn-primary" to={next.to}>
              {v.next(v.stops[next.id]![0])}
            </Link>
          ) : (
            <a className="btn btn-primary" href="/">
              {v.end}
            </a>
          )}
          {next && (
            <a className="btn btn-ghost" href="/" title={v.leave}>
              {v.leaveShort}
            </a>
          )}
        </div>
      </section>
      <div role="status">{kept > 0 && <div className="visit-toast">{v.kept}</div>}</div>
    </>
  );
}

/** À la place de la carte du compte, en bas du menu. */
export function VisitLeave() {
  return (
    <a className="user-card visit-leave" href="/">
      <i className="ico" aria-hidden>
        <IconChevron />
      </i>
      <span className="user-text">
        <span className="user-name">{v.leave}</span>
      </span>
    </a>
  );
}
