// Connecteurs (ADR-0069) : logos, catalogue et anneau de fraîcheur, partagés par la page
// « Connecteurs » et par Paramètres. Logos simplifiés, utilisés pour désigner le service relié.
import { useEffect, useRef, useState, type CSSProperties, type ReactNode } from "react";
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

function Mail() {
  return (
    <svg viewBox="0 0 48 48" aria-hidden>
      <rect x="5" y="10" width="38" height="28" rx="6" fill="#3B6EA8" />
      <path d="m9 16 13 10.2a3.2 3.2 0 0 0 4 0L39 16" fill="none" stroke="#fff" strokeWidth="3.2" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

function Nextcloud() {
  // Trois anneaux reliés, comme le signe du service.
  return (
    <svg viewBox="0 0 48 48" aria-hidden fill="none" stroke="#0082C9" strokeWidth="4">
      <circle cx="24" cy="24" r="8.6" />
      <circle cx="8.4" cy="24" r="4.6" />
      <circle cx="39.6" cy="24" r="4.6" />
    </svg>
  );
}

function WhatsApp() {
  return (
    <svg viewBox="0 0 48 48" aria-hidden>
      <path fill="#25D366" d="M24 5a19 19 0 0 0-16.3 28.7L5 43l9.6-2.6A19 19 0 1 0 24 5z" />
      <path
        fill="#fff"
        d="M17.6 14.6c-.5-1-.9-1-1.4-1-1.5 0-3.9 1.6-3.9 5 0 3.3 2.5 6.6 5.5 9.5 3.7 3.5 7 5.2 10.2 5.2 3 0 5.1-1.7 5.5-3.3.3-1.3.1-1.7-.5-2l-4.5-2.2c-.6-.3-1.1-.2-1.5.4l-1.6 2c-.3.4-.7.5-1.2.2-2.5-1.1-5-3.2-6.6-5.9-.3-.5-.2-.9.2-1.3l1.3-1.6c.4-.4.4-.9.2-1.4z"
      />
    </svg>
  );
}

function Monogram({ letter, color }: { letter: string; color: string }) {
  return (
    <svg viewBox="0 0 48 48" aria-hidden>
      <rect x="5" y="5" width="38" height="38" rx="10" fill={color} />
      <text x="24" y="31.5" textAnchor="middle" fontSize={letter.length > 1 ? 15 : 21} fontWeight="700" fill="#fff" fontFamily="inherit">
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
  imap: Mail,
  webdav: Nextcloud,
  whatsapp: WhatsApp,
  mfiles: () => <Monogram letter="M" color="#2F5D8C" />,
  simulator: () => <Monogram letter="S" color="#5B6470" />,
  user_upload: () => <Monogram letter="D" color="#8A6A1A" />,
  // Feuille de route (CONNECTORS §9) : simples initiales sur un fond neutre, jamais présentées comme disponibles.
  alfresco: () => <Monogram letter="A" color="#4A4F57" />,
  sftp: () => <Monogram letter="S" color="#4A4F57" />,
  s3: () => <Monogram letter="S3" color="#4A4F57" />,
  sql: () => <Monogram letter="DB" color="#4A4F57" />,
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

/** Cadence de synchronisation automatique, en minutes (même règle que la base : urag_sources_due).
 *  `own` : cadence propre à la source, par exemple un dossier de l'ordinateur relu toutes les 3 minutes (ADR-0095). */
export function cadenceMinutes(kind: string, own?: number | null): number | null {
  if (own) return own;
  if (kind === "google_drive" || kind === "microsoft365" || kind === "mfiles" || kind === "imap") return 15;
  if (kind === "webdav") return 30;
  if (kind === "notion" || kind === "slack") return 60;
  return null;
}

export type Freshness = { level: "fresh" | "aging" | "stale" | "error" | "manual" | "never"; ratio: number; minutes: number | null };

/**
 * Fraîcheur d'une source : part de l'intervalle de synchronisation encore « devant » elle.
 * 1 = synchronisée à l'instant, 0 = prochaine synchronisation due. Au-delà de deux intervalles : en retard.
 */
export function freshness(kind: string, lastSync: string | null, status: string, now = Date.now(), own?: number | null): Freshness {
  if (status === "error") return { level: "error", ratio: 1, minutes: null };
  if (!lastSync) return { level: "never", ratio: 0, minutes: null };
  const minutes = Math.max(0, Math.round((now - new Date(lastSync).getTime()) / 60_000));
  const cadence = cadenceMinutes(kind, own);
  if (cadence === null) return { level: "manual", ratio: 1, minutes };
  const ratio = Math.max(0, Math.min(1, 1 - minutes / cadence));
  const level = minutes <= cadence ? "fresh" : minutes <= cadence * 2 ? "aging" : "stale";
  return { level, ratio, minutes };
}

/** Logo entouré de l'anneau de fraîcheur : l'anneau se vide à mesure que les données vieillissent. */
export function FreshLogo({ kind, lastSync, status, cadence }: { kind: string; lastSync: string | null; status: string; cadence?: number | null }) {
  const f = freshness(kind, lastSync, status, Date.now(), cadence);
  const r = 21;
  const length = 2 * Math.PI * r;
  const label = c.freshness(f.level, f.minutes, cadenceMinutes(kind, cadence));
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
  { kind: "webdav", form: "new-webdav", category: "cloud" },
  { kind: "imap", form: "new-imap", category: "messagerie" },
  { kind: "notion", form: "new-notion", category: "wiki" },
  { kind: "slack", form: "new-slack", category: "messagerie" },
  { kind: "mfiles", form: "new-mfiles", category: "ged" },
];

/** Carte du catalogue : logo, nom, promesse, état (reliés, disponible, bientôt).
 * Avec `link` (ADR-0071), la carte entière est un lien : un clic conduit chez le service pour l'accord,
 * puis Ragoria trouve seul ce qu'il peut lire. La saisie manuelle reste proposée sous la carte. */
export function ConnectorCard({
  entry,
  connected,
  onAdd,
  link,
  index = 0,
}: {
  entry: CatalogEntry;
  connected: number;
  onAdd?: () => void;
  link?: string;
  index?: number;
}) {
  const style = { "--i": index } as CSSProperties;
  const info = c.catalog[entry.kind];
  const soon = entry.form === null;
  const body = (state: string, cls: string) => (
    <>
      <span className="connector-card-top">
        <ConnectorLogo kind={entry.kind} size="lg" />
        <span className={`connector-state ${cls}`}>{state}</span>
      </span>
      <span className="connector-name">{info.name}</span>
      <span className="connector-desc">{info.desc}</span>
      <span className="connector-meta">{c.categories[entry.category]}</span>
    </>
  );
  const plain = body(connected ? c.connected(connected) : soon ? c.soon : c.available, connected ? "is-on" : soon ? "is-soon" : "");
  if (link && !soon) {
    return (
      <div className="connector-slot" style={style}>
        <a
          className="connector-card is-link"
          href={link}
          aria-label={c.connectLink(info.name)}
          title={c.linkHint}
          onClick={(e) => e.currentTarget.setAttribute("data-leaving", "")} // trait d'or pendant le départ vers le service
        >
          {body(connected ? c.connected(connected) : c.oneClick, connected ? "is-on" : "is-link")}
          <span className="connector-go" aria-hidden>
            <svg viewBox="0 0 24 24" width="14" height="14">
              <path d="M7 17 17 7M9 7h8v8" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
          </span>
        </a>
        {onAdd && (
          <button type="button" className="connector-manual" aria-label={c.manualLabel(info.add)} onClick={onAdd}>
            {c.manual}
          </button>
        )}
      </div>
    );
  }
  if (soon || !onAdd) {
    return (
      <div className={`connector-card ${soon ? "is-soon" : ""}`} style={style} aria-disabled={soon || undefined}>
        {plain}
      </div>
    );
  }
  return (
    <button type="button" className="connector-card" style={style} aria-label={info.add} onClick={onAdd}>
      {plain}
      <span className="connector-add" aria-hidden>
        +
      </span>
    </button>
  );
}

/** Connecteurs annoncés dans la feuille de route (CONNECTORS §9), affichés « Prévu » dans le ruban. */
export const ROADMAP = ["alfresco", "sftp", "s3", "sql"];

export type RibbonLive = "fresh" | "on" | "error";

/** État vivant d'un type de connecteur, d'après les sources reliées : erreur > à jour > relié. */
export function ribbonLive(
  sources: { kind: string; status: string; enabled: boolean; last_sync_at: string | null; cadence_minutes?: number | null }[],
  now = Date.now(),
): Record<string, RibbonLive> {
  const out: Record<string, RibbonLive> = {};
  for (const src of sources) {
    if (!src.enabled) continue;
    const level = src.status === "error" ? "error" : freshness(src.kind, src.last_sync_at, src.status, now, src.cadence_minutes).level === "fresh" ? "fresh" : "on";
    const prev = out[src.kind];
    if (level === "error" || prev === undefined || (level === "fresh" && prev === "on")) out[src.kind] = level;
  }
  return out;
}

const RIBBON_KEY = "ragoria.ruban.pause";

function readPaused(): boolean {
  try {
    return localStorage.getItem(RIBBON_KEY) === "1";
  } catch {
    return false;
  }
}

function RibbonChip({ kind, state, live, repeat }: { kind: string; state: string; live?: RibbonLive; repeat: boolean }) {
  const name = c.catalog[kind]?.name ?? c.roadmap[kind] ?? kind;
  return (
    <span className={`ribbon-chip${live ? ` is-${live}` : ""}${c.catalog[kind] ? "" : " is-planned"}${repeat ? " is-repeat" : ""}`}>
      <ConnectorLogo kind={kind} size="sm" />
      <span className="ribbon-name">{name}</span>
      <span className="ribbon-state">
        {live && <i className="ribbon-dot" />}
        {state}
      </span>
    </span>
  );
}

/**
 * Ruban des connecteurs (ADR-0070) : deux rangées qui défilent en sens contraire, en pur CSS
 * (transformation seule, calculée par le compositeur). Le ruban est vivant : chaque connecteur relié
 * y montre l'état réel de ses sources (à jour, relié, en erreur). Décoratif pour les lecteurs d'écran
 * (le catalogue en dessous porte les actions) ; en pause au survol, hors de l'écran, sur demande
 * (choix retenu) et immobile si le système demande moins d'animations.
 */
export function ConnectorRibbon({ counts, live }: { counts: Record<string, number>; live: Record<string, RibbonLive> }) {
  const ref = useRef<HTMLDivElement>(null);
  const [paused, setPaused] = useState(readPaused);
  const [visible, setVisible] = useState(true);
  useEffect(() => {
    const el = ref.current;
    if (!el || typeof IntersectionObserver === "undefined") return;
    const io = new IntersectionObserver(([e]) => setVisible(e.isIntersecting));
    io.observe(el);
    return () => io.disconnect();
  }, []);
  const toggle = () => {
    setPaused((p) => {
      try {
        localStorage.setItem(RIBBON_KEY, p ? "0" : "1");
      } catch {
        // préférence non retenue
      }
      return !p;
    });
  };
  const stateOf = (kind: string) => {
    const entry = CATALOG.find((e) => e.kind === kind);
    if (!entry) return c.planned;
    if (counts[kind]) return c.connected(counts[kind]);
    return entry.form ? c.available : c.soon;
  };
  const rows = [CATALOG.map((e) => e.kind), ROADMAP];
  return (
    <div className="ribbon-wrap">
      <div ref={ref} className="ribbon" data-paused={paused || !visible || undefined} aria-hidden>
        {rows.map((kinds, r) => {
          // Chaque moitié de la piste compte au moins dix pastilles : la boucle reste sans couture sur grand écran.
          const copies = Math.max(1, Math.ceil(10 / kinds.length));
          const half = Array.from({ length: copies }, () => kinds).flat();
          const style = { "--dur": `${half.length * 3.6}s` } as CSSProperties;
          return (
            <div key={r} className={`ribbon-row${r % 2 ? " is-reverse" : ""}`} style={style}>
              <div className="ribbon-track">
                {[...half, ...half].map((kind, i) => (
                  <RibbonChip key={i} kind={kind} state={stateOf(kind)} live={live[kind]} repeat={i >= kinds.length} />
                ))}
              </div>
            </div>
          );
        })}
      </div>
      <button type="button" className="ribbon-toggle" aria-pressed={paused} onClick={toggle} title={paused ? c.ribbonPlay : c.ribbonPause}>
        <svg viewBox="0 0 24 24" aria-hidden>
          {paused ? <path d="M8 5.5v13l11-6.5z" fill="currentColor" /> : <path d="M7 5h3.5v14H7zM13.5 5H17v14h-3.5z" fill="currentColor" />}
        </svg>
        <span className="visually-hidden">{c.ribbonPause}</span>
      </button>
    </div>
  );
}
