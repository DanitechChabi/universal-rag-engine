// Connecteurs (ADR-0069) : logos, catalogue et anneau de fraîcheur, partagés par la page
// « Connecteurs » et par Paramètres. Logos simplifiés, utilisés pour désigner le service relié.
import type { CSSProperties, ReactNode } from "react";
import { t } from "../i18n";

const c = t.connectors;

function Folder() {
  return (
    <svg viewBox="0 0 48 48" aria-hidden>
      <path fill="#B88A1E" d="M6 14a4 4 0 0 1 4-4h9l4 4h15a4 4 0 0 1 4 4v2H6z" />
      <path fill="#E9B949" d="M6 19h36v17a4 4 0 0 1-4 4H10a4 4 0 0 1-4-4z" />
      <path fill="#fff" opacity=".35" d="M10 23h28v2H10z" />
    </svg>
  );
}

function Drive() {
  return (
    <svg viewBox="0 0 87.3 78" aria-hidden>
      <path fill="#0066da" d="m6.6 66.85 3.85 6.65c.8 1.4 1.95 2.5 3.3 3.3l13.75-23.8h-27.5c0 1.55.4 3.1 1.2 4.5z" />
      <path fill="#00ac47" d="m43.65 25-13.75-23.8c-1.35.8-2.5 1.9-3.3 3.3l-25.4 44a9.06 9.06 0 0 0 -1.2 4.5h27.5z" />
      <path fill="#ea4335" d="m73.55 76.8c1.35-.8 2.5-1.9 3.3-3.3l1.6-2.75 7.65-13.25c.8-1.4 1.2-2.95 1.2-4.5h-27.502l5.852 11.5z" />
      <path fill="#00832d" d="m43.65 25 13.75-23.8c-1.35-.8-2.9-1.2-4.5-1.2h-18.5c-1.6 0-3.15.45-4.5 1.2z" />
      <path fill="#2684fc" d="m59.8 53h-32.3l-13.75 23.8c1.35.8 2.9 1.2 4.5 1.2h50.8c1.6 0 3.15-.45 4.5-1.2z" />
      <path fill="#ffba00" d="m73.4 26.5-12.7-22c-.8-1.4-1.95-2.5-3.3-3.3l-13.75 23.8 16.15 28h27.45c0-1.55-.4-3.1-1.2-4.5z" />
    </svg>
  );
}

function Microsoft() {
  return (
    <svg viewBox="0 0 48 48" aria-hidden>
      <path fill="#F25022" d="M6 6h17v17H6z" />
      <path fill="#7FBA00" d="M25 6h17v17H25z" />
      <path fill="#00A4EF" d="M6 25h17v17H6z" />
      <path fill="#FFB900" d="M25 25h17v17H25z" />
    </svg>
  );
}

function Notion() {
  return (
    <svg viewBox="0 0 48 48" aria-hidden>
      <rect x="7" y="6" width="34" height="36" rx="5" fill="#fff" stroke="#111" strokeWidth="3" />
      <path fill="#111" d="M15 13h7l9 15V16l-2.5-1v-2H35v2l-2 1v20h-4.5L19 20v13l3 1.2V36h-8v-1.8l2-1.2V16l-1-1z" />
    </svg>
  );
}

function Slack() {
  // Dièse en moulinet : quatre barres arrondies, une par couleur.
  return (
    <svg viewBox="0 0 48 48" aria-hidden>
      <rect x="5" y="15" width="27" height="7" rx="3.5" fill="#36C5F0" />
      <rect x="26" y="5" width="7" height="27" rx="3.5" fill="#2EB67D" />
      <rect x="16" y="26" width="27" height="7" rx="3.5" fill="#ECB22E" />
      <rect x="15" y="16" width="7" height="27" rx="3.5" fill="#E01E5A" />
    </svg>
  );
}

function Monogram({ letter, color }: { letter: string; color: string }) {
  return (
    <svg viewBox="0 0 48 48" aria-hidden>
      <rect x="5" y="5" width="38" height="38" rx="10" fill={color} />
      <text x="24" y="31.5" textAnchor="middle" fontSize="21" fontWeight="700" fill="#fff" fontFamily="inherit">
        {letter}
      </text>
    </svg>
  );
}

const LOGOS: Record<string, () => ReactNode> = {
  local_files: Folder,
  google_drive: Drive,
  microsoft365: Microsoft,
  notion: Notion,
  slack: Slack,
  mfiles: () => <Monogram letter="M" color="#2F5D8C" />,
  simulator: () => <Monogram letter="S" color="#5B6470" />,
  user_upload: () => <Monogram letter="D" color="#8A6A1A" />,
};

/** Logo d'un type de source, dans une tuile neutre (clair comme sombre). */
export function ConnectorLogo({ kind, size = "md" }: { kind: string; size?: "sm" | "md" | "lg" }) {
  const Logo = LOGOS[kind] ?? (() => <Monogram letter="?" color="#5B6470" />);
  return (
    <span className={`connector-logo size-${size}`} data-kind={kind}>
      <Logo />
    </span>
  );
}

/** Cadence de synchronisation automatique, en minutes (même règle que la base : urag_sources_due). */
export function cadenceMinutes(kind: string): number | null {
  if (kind === "google_drive" || kind === "microsoft365") return 15;
  if (kind === "notion") return 60;
  return null;
}

export type Freshness = { level: "fresh" | "aging" | "stale" | "error" | "manual" | "never"; ratio: number; minutes: number | null };

/**
 * Fraîcheur d'une source : part de l'intervalle de synchronisation encore « devant » elle.
 * 1 = synchronisée à l'instant, 0 = prochaine synchronisation due. Au-delà de deux intervalles : en retard.
 */
export function freshness(kind: string, lastSync: string | null, status: string, now = Date.now()): Freshness {
  if (status === "error") return { level: "error", ratio: 1, minutes: null };
  if (!lastSync) return { level: "never", ratio: 0, minutes: null };
  const minutes = Math.max(0, Math.round((now - new Date(lastSync).getTime()) / 60_000));
  const cadence = cadenceMinutes(kind);
  if (cadence === null) return { level: "manual", ratio: 1, minutes };
  const ratio = Math.max(0, Math.min(1, 1 - minutes / cadence));
  const level = minutes <= cadence ? "fresh" : minutes <= cadence * 2 ? "aging" : "stale";
  return { level, ratio, minutes };
}

/** Logo entouré de l'anneau de fraîcheur : l'anneau se vide à mesure que les données vieillissent. */
export function FreshLogo({ kind, lastSync, status }: { kind: string; lastSync: string | null; status: string }) {
  const f = freshness(kind, lastSync, status);
  const r = 21;
  const length = 2 * Math.PI * r;
  const label = c.freshness(f.level, f.minutes, cadenceMinutes(kind));
  return (
    <span className={`fresh-logo fresh-${f.level}`} title={label} role="img" aria-label={`${t.kinds[kind] ?? kind} — ${label}`}>
      <svg viewBox="0 0 48 48" aria-hidden className="fresh-ring">
        <circle cx="24" cy="24" r={r} className="fresh-track" />
        <circle
          cx="24"
          cy="24"
          r={r}
          className="fresh-arc"
          strokeDasharray={length}
          strokeDashoffset={length * (1 - (f.level === "fresh" || f.level === "manual" || f.level === "error" ? Math.max(f.ratio, 0.06) : 0.12))}
        />
      </svg>
      <ConnectorLogo kind={kind} size="sm" />
    </span>
  );
}

export type CatalogEntry = {
  kind: string;
  form: string | null; // formulaire d'ajout ; null : bientôt
  category: "fichiers" | "cloud" | "wiki" | "messagerie" | "ged";
};

/** Catalogue, dans l'ordre d'affichage. */
export const CATALOG: CatalogEntry[] = [
  { kind: "local_files", form: "new", category: "fichiers" },
  { kind: "google_drive", form: "new-drive", category: "cloud" },
  { kind: "microsoft365", form: "new-m365", category: "cloud" },
  { kind: "notion", form: "new-notion", category: "wiki" },
  { kind: "slack", form: null, category: "messagerie" },
  { kind: "mfiles", form: null, category: "ged" },
];

/** Carte du catalogue : logo, nom, promesse, état (reliés, disponible, bientôt). */
export function ConnectorCard({
  entry,
  connected,
  onAdd,
  index = 0,
}: {
  entry: CatalogEntry;
  connected: number;
  onAdd?: () => void;
  index?: number;
}) {
  const style = { "--i": index } as CSSProperties;
  const info = c.catalog[entry.kind];
  const soon = entry.form === null;
  const body = (
    <>
      <span className="connector-card-top">
        <ConnectorLogo kind={entry.kind} size="lg" />
        <span className={`connector-state ${connected ? "is-on" : soon ? "is-soon" : ""}`}>
          {connected ? c.connected(connected) : soon ? c.soon : c.available}
        </span>
      </span>
      <span className="connector-name">{info.name}</span>
      <span className="connector-desc">{info.desc}</span>
      <span className="connector-meta">{c.categories[entry.category]}</span>
    </>
  );
  if (soon || !onAdd) {
    return (
      <div className={`connector-card ${soon ? "is-soon" : ""}`} style={style} aria-disabled={soon || undefined}>
        {body}
      </div>
    );
  }
  return (
    <button type="button" className="connector-card" style={style} aria-label={info.add} onClick={onAdd}>
      {body}
      <span className="connector-add" aria-hidden>
        +
      </span>
    </button>
  );
}
