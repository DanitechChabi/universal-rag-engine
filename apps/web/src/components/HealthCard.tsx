// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// État de Ragoria (ADR-0095) : un verdict en une phrase, puis le détail en mots de tous les jours, et un seul bouton
// quand il y a quelque chose à remettre en ordre.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type ReactNode } from "react";
import { Link } from "react-router";
import { api, ApiError, post } from "../api";
import { isDesktop } from "../desktop";
import { t } from "../i18n";
import { size } from "./AiChoice";
import { IconCheck, IconDocuments, IconDrive, IconFile, IconHistory, IconPlug } from "./icons";

const h = t.health;

export type Health = {
  documents: number;
  index: { available: boolean; lost: number; restoring: number };
  failed: { count: number; items: { id: string; title: string; reason: string | null }[] };
  pending: number;
  away: { name: string; reason: string }[];
  last_backup: string | null;
  disk: { free: number; total: number } | null;
  database_bytes: number;
};

const DAY = 86_400_000;
const nf = new Intl.NumberFormat("fr-FR");
export const LOW_DISK = 2_000_000_000;

export type Line = { id: "documents" | "failed" | "backup" | "disk" | "away"; tone: "ok" | "warn" | "danger"; text: string; hint?: string };

/** Les faits, dits simplement. Une sauvegarde ne compte que là où Ragoria la fait lui-même (application Windows). */
export function lines(x: Health, onPc: boolean, now = Date.now()): Line[] {
  const out: Line[] = [];
  if (!x.index.available) out.push({ id: "documents", tone: "danger", text: h.indexDown, hint: h.indexDownHint });
  else if (x.index.restoring) out.push({ id: "documents", tone: "warn", text: h.restoring(nf.format(x.index.restoring)), hint: h.restoringHint });
  else if (x.index.lost) out.push({ id: "documents", tone: "warn", text: h.lost(nf.format(x.index.lost), x.index.lost), hint: h.lostHint });
  else out.push({ id: "documents", tone: "ok", text: x.documents ? h.documents(nf.format(x.documents), x.documents) : h.noDocuments });
  if (x.failed.count) out.push({ id: "failed", tone: "warn", text: h.failed(nf.format(x.failed.count), x.failed.count) });
  for (const a of x.away) out.push({ id: "away", tone: "warn", text: h.away(a.name), hint: a.reason });
  if (onPc) {
    const days = x.last_backup ? Math.floor((now - new Date(x.last_backup).getTime()) / DAY) : null;
    if (days === null) out.push({ id: "backup", tone: x.documents ? "warn" : "ok", text: h.noBackup, hint: h.noBackupHint });
    else out.push({ id: "backup", tone: days > 10 ? "warn" : "ok", text: h.backup(days), hint: days > 10 ? h.oldBackupHint : undefined });
  }
  if (x.disk) {
    const low = x.disk.free < LOW_DISK;
    out.push({ id: "disk", tone: low ? "danger" : "ok", text: low ? h.lowDisk(size(x.disk.free)) : h.disk(size(x.disk.free)), hint: low ? h.lowDiskHint : undefined });
  }
  const rank = { danger: 0, warn: 1, ok: 2 }; // le plus grave en premier
  return out.sort((a, b) => rank[a.tone] - rank[b.tone]);
}

export function verdict(all: Line[], busy: boolean): { tone: Line["tone"] | "busy"; text: string } {
  const wrong = all.filter((l) => l.tone !== "ok");
  if (busy && !wrong.some((l) => l.tone === "danger")) return { tone: "busy", text: h.busy };
  if (!wrong.length) return { tone: "ok", text: h.fine };
  return { tone: wrong.some((l) => l.tone === "danger") ? "danger" : "warn", text: h.wrong(wrong.length) };
}

const ICONS: Record<Line["id"], ReactNode> = {
  documents: <IconDocuments />,
  failed: <IconFile />,
  backup: <IconHistory />,
  disk: <IconDrive />,
  away: <IconPlug />,
};

export function HealthCard() {
  const qc = useQueryClient();
  const [note, setNote] = useState<{ tone: "ok" | "error"; text: string } | null>(null);
  const health = useQuery({
    queryKey: ["health"],
    queryFn: () => api<Health>("/admin/entretien"),
    refetchInterval: (q) => (q.state.data && (q.state.data.pending || q.state.data.index.restoring) ? 4000 : 60_000),
  });
  const refresh = () => {
    for (const key of ["health", "jobs", "backups"]) void qc.invalidateQueries({ queryKey: [key] });
  };
  const failed = (e: Error) => setNote({ tone: "error", text: e instanceof ApiError ? e.message : t.errors.generic });
  const repair = useMutation({
    mutationFn: () => post<{ restored: number; retried: number; removed: number }>("/admin/entretien"),
    onSuccess: () => {
      setNote({ tone: "ok", text: h.repairing });
      refresh();
    },
    onError: failed,
  });
  const save = useMutation({
    mutationFn: () => post("/admin/backup"),
    onSuccess: () => {
      setNote({ tone: "ok", text: h.saving });
      refresh();
    },
    onError: failed,
  });
  const x = health.data;
  if (!x) return health.isError ? null : <section className="health-card is-loading" aria-hidden />;

  const onPc = isDesktop();
  const all = lines(x, onPc);
  const v = verdict(all, x.pending > 0 || x.index.restoring > 0);
  const repairable = onPc && (x.index.lost > 0 || x.failed.count > 0) && !x.index.restoring;
  const backup = all.find((l) => l.id === "backup");
  return (
    <section id="reglage-etat" className={`health-card tone-${v.tone}`} aria-labelledby="health-title">
      <header>
        <span className="health-pulse" aria-hidden>
          {v.tone === "ok" ? <IconCheck /> : null}
        </span>
        <div>
          <p className="health-label">{h.title}</p>
          <h2 id="health-title" aria-live="polite">
            {v.text}
          </h2>
        </div>
        {(repairable || (onPc && backup)) && (
          <div className="health-actions">
            {repairable && (
              <button className="btn btn-primary" type="button" disabled={repair.isPending} onClick={() => repair.mutate()}>
                {h.repair}
              </button>
            )}
            {onPc && backup && (
              <button className={repairable ? "btn btn-ghost" : "btn"} type="button" disabled={save.isPending} onClick={() => save.mutate()}>
                {h.save}
              </button>
            )}
          </div>
        )}
      </header>
      {note && (
        <p className={`health-note ${note.tone === "error" ? "text-danger" : ""}`} role="status">
          {note.text}
        </p>
      )}
      <ul className="health-lines">
        {all.map((l, i) => (
          <li key={`${l.id}-${i}`} className={`health-line tone-${l.tone}`}>
            <span className="health-ico" aria-hidden>
              {ICONS[l.id]}
            </span>
            <span className="health-text">
              <span>{l.text}</span>
              {l.hint && <span className="health-hint">{l.hint}</span>}
              {l.id === "failed" && (
                <details>
                  <summary>{h.which}</summary>
                  <ul>
                    {x.failed.items.map((d) => (
                      <li key={d.id}>
                        <strong>{d.title}</strong>
                        {d.reason && <span>{d.reason}</span>}
                      </li>
                    ))}
                  </ul>
                  {x.failed.count > x.failed.items.length && <Link to="/documents?status=failed">{h.all}</Link>}
                </details>
              )}
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}
