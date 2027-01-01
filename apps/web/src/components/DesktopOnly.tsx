// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
import { useState, type ReactNode } from "react";
import { t } from "../i18n";
import { VISIT_BASE } from "../visite";
import { IconAdmin, IconEdit, IconLock, IconShield, IconSources } from "./icons";

const d = t.desktopOnly;
export const DOWNLOAD_URL = "https://ragoria.vercel.app/#telecharger";

/** Démonstration publique (ADR-0047) : fonctions montrées mais grisées, réservées à l'application de bureau. */
export function DesktopOnlyNav() {
  const [open, setOpen] = useState<string | null>(null);
  const items: { key: string; label: string; icon: ReactNode; why: string; screen: string }[] = [
    { key: "sources", label: d.sources, icon: <IconSources />, why: d.sourcesWhy, screen: "/connecteurs" },
    { key: "renaming", label: d.renaming, icon: <IconEdit />, why: d.renamingWhy, screen: "/renommage" },
    { key: "backups", label: d.backups, icon: <IconShield />, why: d.backupsWhy, screen: "/administration?onglet=sauvegardes" },
  ];
  const current = items.find((i) => i.key === open);
  return (
    <div className="desk-only">
      <p className="sb-label">{t.visit.group}</p>
      <nav className="nav" aria-label={t.visit.group}>
        {/* Vrai lien : la page est rechargée, la visite n'a plus rien en commun avec la session (ADR-0115). */}
        <a className="desk-visit" href={VISIT_BASE} title={t.visit.enterHint}>
          <i className="ico">
            <IconAdmin />
          </i>
          <span>{t.visit.enter}</span>
        </a>
      </nav>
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
          <a href={`${VISIT_BASE}${current.screen}`}>{d.see}</a>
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
