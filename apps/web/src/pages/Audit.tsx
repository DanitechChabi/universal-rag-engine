// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
import { PageHead } from "../components/PageHead";
import { IconDownload } from "../components/icons";
import { useInfiniteQuery } from "@tanstack/react-query";
import { useState } from "react";
import { api, API } from "../api";
import { formatDate, LoadError } from "../components/ui";
import { t } from "../i18n";

const m = t.audit;
const PAGE = 100;

type Entry = {
  id: number;
  at: string;
  action: string;
  outcome: string;
  actor: string | null;
  target_type: string | null;
  target_id: string | null;
  ip: string | null;
  details: Record<string, unknown>;
};
/** Libellé lisible d'une action (le code technique reste au survol et dans l'export CSV). */
export function actionLabel(code: string): string {
  return t.dashboard.actions[code] ?? code;
}

/** Détails d'une entrée, lisibles : « question : … · source : … » au lieu d'un bloc JSON. */
export function detailsText(details: Record<string, unknown>): string {
  return Object.entries(details)
    .filter(([, v]) => v !== null && v !== undefined && v !== "")
    .map(([k, v]) => `${k.replace(/_/g, " ")} : ${typeof v === "object" ? JSON.stringify(v) : String(v)}`)
    .join(" · ");
}

type Page = { total: number; items: Entry[]; actions: string[] };

export function Audit() {
  const [filters, setFilters] = useState({ action: "", outcome: "", start: "", end: "" });
  const params = new URLSearchParams(Object.entries(filters).filter(([, v]) => v) as [string, string][]);
  const query = useInfiniteQuery({
    queryKey: ["audit", filters],
    initialPageParam: 0,
    queryFn: ({ pageParam }) => api<Page>(`/admin/audit?${params}&limit=${PAGE}&offset=${pageParam}`),
    getNextPageParam: (last, pages) => {
      const shown = pages.reduce((n, p) => n + p.items.length, 0);
      return shown < last.total ? shown : undefined;
    },
  });
  const entries = query.data?.pages.flatMap((p) => p.items) ?? [];
  const first = query.data?.pages[0];
  const set = (key: keyof typeof filters) => (e: { target: { value: string } }) =>
    setFilters({ ...filters, [key]: e.target.value });

  return (
    <div className="page">
      <PageHead title={m.title} intro={m.intro}>
        <a className="btn" href={`${API}/admin/audit?${params}&format=csv`} download>
          <IconDownload />
          {m.export}
        </a>
      </PageHead>
      <div className="card card-pad filters">
        <label className="field">
          <span>{m.action}</span>
          <select className="input" value={filters.action} onChange={set("action")}>
            <option value="">{m.allActions}</option>
            {first?.actions.map((a) => (
              <option key={a} value={a}>
                {actionLabel(a)}
              </option>
            ))}
          </select>
        </label>
        <label className="field">
          <span>{m.outcome}</span>
          <select className="input" value={filters.outcome} onChange={set("outcome")}>
            <option value="">{m.allOutcomes}</option>
            {Object.entries(m.outcomes).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </select>
        </label>
        <label className="field">
          <span>{m.start}</span>
          <input className="input" type="date" value={filters.start} onChange={set("start")} />
        </label>
        <label className="field">
          <span>{m.end}</span>
          <input className="input" type="date" value={filters.end} onChange={set("end")} />
        </label>
      </div>
      {query.isError && !first && <LoadError onRetry={() => void query.refetch()} />}
      {first && (
        <p className="small muted">{first.total === 0 ? m.empty : m.count(entries.length, first.total)}</p>
      )}
      {entries.length > 0 && (
        <div className="card table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th>{m.at}</th>
                <th>{m.action}</th>
                <th>{m.outcome}</th>
                <th>{m.actor}</th>
                <th>{m.target}</th>
                <th className="m-hide">{m.ip}</th>
                <th>{m.details}</th>
              </tr>
            </thead>
            <tbody>
              {entries.map((e) => (
                <tr key={e.id}>
                  <td className="nowrap small">{formatDate(e.at, true)}</td>
                  <td className="small" title={e.action}>
                    {actionLabel(e.action)}
                  </td>
                  <td>
                    <span className={`badge ${e.outcome === "success" ? "badge-ok" : "badge-warn"}`}>
                      {m.outcomes[e.outcome] ?? e.outcome}
                    </span>
                  </td>
                  <td>{e.actor ?? "—"}</td>
                  <td className="small">{e.target_type ?? ""}</td>
                  <td className="mono small m-hide">{e.ip ?? ""}</td>
                  <td className="small audit-details">{detailsText(e.details)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {query.hasNextPage && (
        <button className="btn btn-ghost" type="button" disabled={query.isFetchingNextPage} onClick={() => void query.fetchNextPage()}>
          {m.more}
        </button>
      )}
    </div>
  );
}
