// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Lecture en cours, visible depuis tous les écrans (GET /indexing) : carte dans la colonne latérale,
// anneau dans le panneau réduit, pastille dans la barre du haut sur téléphone.
//
// Un document répond dès que ses mots sont lus ; son sens se calcule ensuite (ADR-0145). La carte le dit à la
// personne : elle peut déjà demander, et n'attend pas la fin.
//
// Sur batterie, les longues lectures attendent le courant (ADR-0151). La carte dit combien, et laisse le choix.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type CSSProperties, useEffect, useRef, useState } from "react";
import { Link } from "react-router";
import { api } from "../api";
import { t } from "../i18n";
import { IconAlert, IconBattery, IconCheck } from "./icons";

export type Indexing = {
  active: boolean;
  scanning: boolean;
  running: { name: string; progress: number | null }[];
  running_count: number;
  queued: number;
  done: number;
  failed: number;
  refining?: number;
  battery?: { waiting: number; charge: number | null; low: boolean } | null;
};

const x = t.indexing;
const SHOW_DONE_MS = 4500;

export const indexingQuery = {
  queryKey: ["indexing"],
  queryFn: () => api<Indexing>("/indexing"),
};

// Avancement : terminés + part déjà faite des documents en cours, sur le total du lot.
function measure(d: Indexing) {
  const total = d.done + d.failed + d.queued + d.running_count;
  const partial = d.running.reduce((s, r) => s + (r.progress ?? 0), 0);
  const finished = d.done + d.failed;
  return { total, finished, ratio: total ? Math.min(1, (finished + partial) / total) : null };
}

/** État partagé par les trois présentations ; `null` quand il n'y a rien à montrer. */
export function useIndexing(enabled: boolean) {
  const qc = useQueryClient();
  const q = useQuery({
    ...indexingQuery,
    enabled,
    // Suivi serré pendant un traitement, lent au repos (un dépôt relance aussitôt la requête).
    refetchInterval: (query) => (query.state.data?.active ? 2500 : query.state.data?.refining || query.state.data?.battery ? 6000 : 20_000),
  });
  const data = q.data;
  const wasActive = useRef(false);
  const lastFinished = useRef<number | null>(null);
  const [finished, setFinished] = useState<Indexing | null>(null);
  const most = useRef(0); // le plus grand nombre de documents à étudier depuis que le calcul a commencé
  most.current = data?.refining ? Math.max(most.current, data.refining) : 0;

  useEffect(() => {
    if (!data) return;
    const count = data.done + data.failed;
    const before = lastFinished.current;
    lastFinished.current = count;
    if (data.active) {
      wasActive.current = true;
      setFinished(null);
      return;
    }
    // Lot terminé, même s'il a été traité entre deux interrogations (aucun état « en cours » vu).
    const grew = before !== null && count > before;
    if (!wasActive.current && !grew) return;
    // Fin d'un lot : les listes de documents se mettent à jour, le bilan reste affiché un instant.
    wasActive.current = false;
    setFinished(data);
    for (const key of ["my-documents", "readable", "documents", "document", "dashboard", "sources"]) {
      void qc.invalidateQueries({ queryKey: [key] });
    }
  }, [data, qc]);

  useEffect(() => {
    if (!finished) return;
    const timer = window.setTimeout(() => setFinished(null), SHOW_DONE_MS);
    return () => window.clearTimeout(timer);
  }, [finished]);

  if (data?.active) return { phase: "active" as const, data, ...measure(data) };
  if (finished) return { phase: "done" as const, data: finished, ...measure(finished) };
  if (data?.battery) return { phase: "battery" as const, data, total: 0, finished: 0, ratio: null };
  if (data?.refining) {
    const finishedSoFar = most.current - data.refining;
    return { phase: "refining" as const, data, total: most.current, finished: finishedSoFar, ratio: finishedSoFar / most.current };
  }
  return null;
}

type State = NonNullable<ReturnType<typeof useIndexing>>;

function title(s: State): string {
  if (s.phase === "done") return s.data.failed ? x.doneWithFailures(s.data.failed) : x.done;
  if (s.phase === "battery") return s.data.battery?.low ? x.batteryLow : x.battery;
  if (s.phase === "refining") return x.refining;
  if (!s.total) return x.scanning;
  return x.running;
}

/** Ce qui se lit en ce moment ; pour un long document, la part déjà lue. */
function detail(s: State): string {
  if (s.phase === "done") return x.doneHint;
  if (s.phase === "battery") return x.batteryWaiting(s.data.battery?.waiting ?? 0);
  if (s.phase === "refining") return x.refiningCount(s.data.refining ?? 0);
  const current = s.data.running[0];
  if (current) return current.progress ? x.part(current.name, Math.round(current.progress * 100)) : current.name;
  return s.data.queued ? x.waiting(s.data.queued) : x.scanningHint;
}

function Ring({ ratio, done, failed }: { ratio: number | null; done?: boolean; failed?: boolean }) {
  return (
    <span
      className={`ix-ring ${ratio === null ? "indeterminate" : ""} ${done ? "is-done" : ""} ${failed ? "is-failed" : ""}`}
      style={{ "--p": ratio ?? 0.25 } as CSSProperties}
      aria-hidden
    >
      {done && (failed ? <IconAlert /> : <IconCheck />)}
    </span>
  );
}

/** Sur batterie : la personne peut préférer ses documents à sa batterie. Sous la réserve, la question ne se pose plus. */
function StudyAnyway() {
  const qc = useQueryClient();
  const go = useMutation({
    mutationFn: () => api<Indexing>("/indexing/battery", { method: "POST" }),
    onSuccess: (now) => qc.setQueryData(indexingQuery.queryKey, now),
  });
  return (
    <button type="button" className="ix-go" disabled={go.isPending} onClick={() => go.mutate()}>
      {go.isError ? x.batteryFailed : x.batteryGo}
    </button>
  );
}

/** Carte de la colonne latérale (et anneau seul quand le panneau est réduit). */
export function IndexingCard({ state, to }: { state: State | null; to: string }) {
  // La carte reste montée le temps de sa sortie animée.
  const [shown, setShown] = useState(state);
  useEffect(() => {
    if (state) setShown(state);
  }, [state]);
  const s = state ?? shown;
  if (!s) return null;
  const isDone = s.phase === "done";
  const onBattery = s.phase === "battery";
  const label = title(s);
  return (
    <div
      className={`ix ${state ? "open" : "closing"} ${isDone ? "is-done" : ""}`}
      onTransitionEnd={(e) => {
        if (!state && e.target === e.currentTarget) setShown(null);
      }}
    >
      <div className="ix-box">
        <Link className="ix-card" to={to} title={onBattery ? x.batteryWhy : s.phase === "refining" ? x.refiningWhy : label} aria-label={`${label} — ${x.open}`}>
          {onBattery ? <span className="ix-power" aria-hidden><IconBattery /></span> : <Ring ratio={isDone ? 1 : s.ratio} done={isDone} failed={isDone && s.data.failed > 0} />}
          <span className="ix-body">
            <span className="ix-head">
              <span className="ix-title" role="status" aria-live="polite">{label}</span>
              {s.total > 0 && s.phase !== "refining" && <span className="ix-count">{x.count(s.finished, s.total)}</span>}
              {onBattery && typeof s.data.battery?.charge === "number" && <span className="ix-count">{s.data.battery.charge} %</span>}
            </span>
            <span className={`ix-file ${onBattery ? "whole" : ""}`}>{detail(s)}</span>
            {!onBattery && (
              <span className={`ix-bar ${s.ratio === null && !isDone ? "indeterminate" : ""}`} aria-hidden>
                <span style={{ transform: `scaleX(${isDone ? 1 : (s.ratio ?? 0)})` }} />
              </span>
            )}
          </span>
        </Link>
        {state?.phase === "battery" && !s.data.battery?.low && <StudyAnyway />}
      </div>
    </div>
  );
}

/** Pastille de la barre du haut (téléphone), visible sans ouvrir le menu. */
export function IndexingPill({ state, to }: { state: State | null; to: string }) {
  // Rien n'est à attendre : la barre du haut reste libre.
  if (!state || state.phase === "refining" || state.phase === "battery") return null;
  const isDone = state.phase === "done";
  const label = title(state);
  return (
    <Link className={`ix-pill ${isDone ? "is-done" : ""}`} to={to} title={label} aria-label={`${label} — ${x.open}`}>
      <Ring ratio={isDone ? 1 : state.ratio} done={isDone} failed={isDone && state.data.failed > 0} />
      <span>{state.total > 0 ? x.count(state.finished, state.total) : x.short}</span>
    </Link>
  );
}
