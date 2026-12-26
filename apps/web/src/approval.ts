// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Accord donné dans la page Nextcloud (Login Flow v2) : on demande toutes les deux secondes et demie s'il est là.
// Partagé par « Mes comptes » (ADR-0092) et par la connexion d'équipe (ADR-0113).
import { useEffect, useRef } from "react";
import { ApiError, post } from "./api";

export type ApprovalFlow = { login_url: string; ticket: string };

export function useApproval<T extends { state: "waiting" | "connected" }>(
  path: string,
  flow: ApprovalFlow | null,
  onDone: (r: T) => void,
  onFail: (e: unknown) => void,
) {
  const handlers = useRef({ onDone, onFail });
  handlers.current = { onDone, onFail };
  useEffect(() => {
    if (!flow) return;
    let stopped = false;
    let timer = 0;
    const ask = async () => {
      try {
        const r = await post<T>(path, { ticket: flow.ticket });
        if (stopped) return;
        if (r.state === "connected") return handlers.current.onDone(r);
      } catch (e) {
        if (stopped) return;
        // Coupure passagère (téléphone passé dans une autre application) : on continue d'attendre.
        if (e instanceof ApiError && e.status >= 400 && e.status < 500) return handlers.current.onFail(e);
      }
      timer = window.setTimeout(ask, 2500);
    };
    timer = window.setTimeout(ask, 2500);
    return () => {
      stopped = true;
      window.clearTimeout(timer);
    };
  }, [path, flow]);
}
