// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// L'IA en ligne ne répond plus (connexion coupée, questions du jour épuisées) et rien ne prend le relais : au lieu
// de s'arrêter à un message d'erreur, Ragoria propose d'installer celle de l'ordinateur, puis de reposer la question
// (ADR-0095). Application Windows seulement ; muet si l'ordinateur est trop petit ou si elle est déjà installée.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Link } from "react-router";
import { api, ApiError, post } from "../api";
import { ORG_ADMIN, useAuth } from "../auth";
import { t } from "../i18n";
import { size, type LocalStatus } from "./AiChoice";
import { IconCheck, IconModel } from "./icons";

const o = t.localOffer;

export function LocalAiOffer({ onRetry }: { onRetry?: () => void }) {
  const qc = useQueryClient();
  const { can } = useAuth();
  const [started, setStarted] = useState(false); // installée depuis cette carte : on propose de reposer la question
  const [connected, setConnected] = useState(() => navigator.onLine);
  useEffect(() => {
    const look = () => setConnected(navigator.onLine);
    window.addEventListener("online", look);
    window.addEventListener("offline", look);
    return () => {
      window.removeEventListener("online", look);
      window.removeEventListener("offline", look);
    };
  }, []);
  const local = useQuery({
    queryKey: ["ai-local"],
    queryFn: () => api<LocalStatus>("/admin/ai/local"),
    retry: false,
    enabled: can(...ORG_ADMIN),
    refetchInterval: (q) => {
      const s = q.state.data;
      return s?.available && (s.state === "downloading" || s.state === "testing") ? 1000 : false;
    },
  });
  const install = useMutation({
    mutationFn: (model: string) => post("/admin/ai/local", { model }),
    onSuccess: () => {
      setStarted(true);
      void qc.invalidateQueries({ queryKey: ["ai-local"] });
    },
  });

  const s = local.data;
  if (!s?.available) return null;
  const busy = s.state === "downloading" || s.state === "testing";
  const model = s.choices.find((x) => x.id === s.recommended);
  if (s.state === "ready" ? !started : !busy && !model) return null;

  return (
    <section className="local-offer" aria-label={o.title}>
      <span className="local-offer-ico" aria-hidden>{s.state === "ready" ? <IconCheck /> : <IconModel />}</span>
      <div className="local-offer-body">
        <strong aria-live="polite">{s.state === "ready" ? o.ready : s.state === "testing" ? o.testing : busy ? o.downloading : o.title}</strong>
        {busy ? (
          <>
            <span
              className={`acc-bar ${s.state === "testing" ? "is-unknown" : ""}`}
              role="progressbar"
              aria-label={o.downloading}
              aria-valuemin={0}
              aria-valuemax={100}
              aria-valuenow={s.state === "testing" ? undefined : Math.round(s.pct ?? 0)}
            >
              <span style={s.state === "testing" ? undefined : { width: `${s.pct ?? 0}%` }} />
            </span>
            <span>{s.message ?? t.aiChoice.local.goOn}</span>
          </>
        ) : s.state === "ready" ? (
          <span>{o.readyText}</span>
        ) : (
          <span>{connected ? o.text : o.later}</span>
        )}
        {(s.state === "error" || install.error) && (
          <span className="local-offer-error" role="alert">
            {install.error instanceof ApiError ? install.error.message : (s.message ?? t.errors.generic)}
          </span>
        )}
        {!busy && (
          <span className="local-offer-actions">
            {s.state === "ready" ? (
              onRetry && <button type="button" className="btn btn-primary small" onClick={onRetry}>{o.ask}</button>
            ) : (
              <button type="button" className="btn btn-primary small" disabled={!connected || install.isPending} onClick={() => model && install.mutate(model.id)}>
                {t.aiChoice.local.install(size(model ? model.size - model.done : 0))}
              </button>
            )}
            {s.state !== "ready" && <Link className="btn btn-ghost small" to="/administration?onglet=ia&reglage=choix-ia">{o.more}</Link>}
          </span>
        )}
      </div>
    </section>
  );
}
