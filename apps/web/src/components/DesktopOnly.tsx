import { useState, type ReactNode } from "react";
import { t } from "../i18n";
import { IconEdit, IconLock, IconShield, IconSources } from "./icons";

const d = t.desktopOnly;
export const DOWNLOAD_URL = "https://ragoria.vercel.app/#telecharger";

/** Démonstration publique (ADR-0047) : fonctions montrées mais grisées, réservées à l'application de bureau. */
export function DesktopOnlyNav() {
  const [open, setOpen] = useState<string | null>(null);
  const items: { key: string; label: string; icon: ReactNode; why: string }[] = [
    { key: "sources", label: d.sources, icon: <IconSources />, why: d.sourcesWhy },
    { key: "renaming", label: d.renaming, icon: <IconEdit />, why: d.renamingWhy },
    { key: "backups", label: d.backups, icon: <IconShield />, why: d.backupsWhy },
  ];
  const current = items.find((i) => i.key === open);
  return (
    <div className="desk-only">
      <p className="sb-label">{d.title}</p>
      <div className="nav" role="group" aria-label={d.title}>
        {items.map((i) => (
          <button
            key={i.key}
            type="button"
            className="desk-item"
            aria-label={`${i.label} : ${d.available.toLowerCase()}`}
            aria-expanded={open === i.key}
            title={d.available}
            onClick={() => setOpen(open === i.key ? null : i.key)}
          >
            <i className="ico">{i.icon}</i>
            <span>{i.label}</span>
            <i className="desk-lock">
              <IconLock />
            </i>
          </button>
        ))}
      </div>
      {current && (
        <div className="desk-note" role="note" key={current.key}>
          <strong>{d.available}</strong>
          <span>{current.why}</span>
          <a href={DOWNLOAD_URL} target="_blank" rel="noreferrer">
            {d.discover}
          </a>
        </div>
      )}
    </div>
  );
}

/** Encadré grisé à la place d'une fonction réservée à l'application de bureau. */
export function DesktopOnlyCard({ label, why }: { label: string; why: string }) {
  return (
    <div className="desk-card" role="note">
      <i className="desk-card-ico">
        <IconLock />
      </i>
      <div>
        <strong>
          {label} · {d.available}
        </strong>
        <p className="small muted">{why}</p>
        <a className="small" href={DOWNLOAD_URL} target="_blank" rel="noreferrer">
          {d.discover}
        </a>
      </div>
    </div>
  );
}
