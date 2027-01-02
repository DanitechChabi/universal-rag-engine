// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Paramètres (ADR-0069) : profil, personnalisation de l'IA, connecteurs, apparence, sécurité,
// rangés en sections ; un seul endroit pour tout ce qui ne regarde que soi.
import { PageHead } from "../components/PageHead";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useRef, useState, type FormEvent, type ReactNode } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";
import { agentsQuery } from "../agents";
import { api, ApiError } from "../api";
import { CAN_ASK, DOC_ADMIN, ORG_ADMIN, useAuth } from "../auth";
import { AgentAvatar } from "../components/AgentAvatar";
import { CATALOG, ConnectorLogo } from "../components/Connectors";
import { HealthCard } from "../components/HealthCard";
import { IconBot, IconDesktop, IconLock, IconShare, IconSources, IconSparkle, IconTheme } from "../components/icons";
import { useSpotlight } from "../components/SettingsSearch";
import { PersonalAccounts, useAccounts } from "../components/PersonalAccounts";
import { SharedLinks } from "../components/ShareLink";
import { LoadError } from "../components/ui";
import { isDesktop } from "../desktop";
import { t } from "../i18n";
import { applyTheme, readTheme, type Theme } from "../theme";
import { AndroidServer, DesktopCard } from "./Account";

const m = t.account;
const p = t.settings;

export type Preferences = {
  longueur: "courte" | "detaillee" | null;
  presentation: "listes" | "paragraphes" | null;
  ton: "chaleureux" | "direct" | null;
  niveau: "simple" | "expert" | null;
  agent: string | null;
};
type StyleKey = "longueur" | "presentation" | "ton" | "niveau";
const STYLE_KEYS: StyleKey[] = ["longueur", "presentation", "ton", "niveau"];

type SectionId = "profil" | "personnalisation" | "connecteurs" | "partage" | "apparence" | "securite" | "ordinateur";

/** Réglage cherché (« ?reglage= ») → section qui le porte. */
const SECTION_OF: Record<string, SectionId> = {
  preferences: "personnalisation",
  "agent-defaut": "personnalisation",
  drive: "connecteurs",
  "mes-comptes": "connecteurs",
  "liens-partages": "partage",
  theme: "apparence",
  "mot-de-passe": "securite",
  fenetre: "ordinateur",
  etat: "ordinateur",
};
const sectionOf = (id: string) => SECTION_OF[id];

// ---------------------------------------------------------------- aperçu vivant

/**
 * Aperçu vivant : la même question, rédigée selon les réglages choisis, avant toute vraie question.
 * Texte d'exemple fixe (aucun appel au modèle), pour voir l'effet de chaque réglage d'un coup d'œil.
 */
export function previewAnswer(pr: Pick<Preferences, StyleKey>): { intro: string | null; points: string[]; outro: string | null; list: boolean } {
  const simple = pr.niveau === "simple";
  const expert = pr.niveau === "expert";
  const facts = [
    simple ? "Vous avez droit à 4 jours de congé payé pour votre mariage [1]." : expert ? "Le congé pour événement familial est de quatre jours ouvrables [1]." : "Le congé pour mariage est de 4 jours ouvrables [1].",
    simple ? "Donnez une copie de l'acte de mariage au service RH [1]." : expert ? "La demande est accompagnée d'une copie de l'acte de mariage [1]." : "Il faut joindre l'acte de mariage à la demande [1].",
    simple ? "Prenez ces jours dans le mois du mariage [1]." : expert ? "Les jours sont pris dans le mois qui entoure l'événement [1]." : "Ces jours se prennent autour de la date du mariage [1].",
  ];
  const count = pr.longueur === "courte" ? 1 : pr.longueur === "detaillee" ? 3 : 2;
  const intro = pr.ton === "chaleureux" ? p.preview.introWarm : pr.ton === "direct" ? null : p.preview.introNeutral;
  const outro = pr.ton === "chaleureux" && pr.longueur !== "courte" ? p.preview.outroWarm : null;
  return { intro, points: facts.slice(0, count), outro, list: pr.presentation === "listes" || (pr.presentation === null && count === 3) };
}

/** Portrait de réponse : les réglages dits en une phrase, comme on les dirait à quelqu'un. */
export function portrait(pr: Preferences, agentName: string | null): string {
  const bits = [
    pr.longueur ? p.portrait.longueur[pr.longueur] : null,
    pr.presentation ? p.portrait.presentation[pr.presentation] : null,
    pr.ton ? p.portrait.ton[pr.ton] : null,
    pr.niveau ? p.portrait.niveau[pr.niveau] : null,
  ].filter(Boolean) as string[];
  const style = bits.length ? p.portrait.styled(bits) : p.portrait.plain;
  return agentName ? `${style} ${p.portrait.agent(agentName)}` : style;
}

function LivePreview({ prefs }: { prefs: Preferences }) {
  const a = previewAnswer(prefs);
  const key = STYLE_KEYS.map((k) => prefs[k] ?? "-").join(".");
  return (
    <figure className="live-preview" aria-label={p.preview.label}>
      <figcaption>
        <span className="live-dot" aria-hidden /> {p.preview.label}
      </figcaption>
      <div className="live-q">{p.preview.question}</div>
      <div className="live-a" key={key} aria-live="polite">
        <img className="live-avatar" src="/logo.svg" alt="" aria-hidden />
        <div className="live-body">
          {a.intro && <p>{a.intro}</p>}
          {a.list ? (
            <ul>
              {a.points.map((x) => (
                <li key={x}>{x}</li>
              ))}
            </ul>
          ) : (
            <p>{a.points.join(" ")}</p>
          )}
          {a.outro && <p>{a.outro}</p>}
          <span className="live-cite">[1] {p.preview.source}</span>
        </div>
      </div>
    </figure>
  );
}

// ---------------------------------------------------------------- sections

function Segmented({ name, label, value, options, onChange }: { name: string; label: string; value: string; options: Record<string, string>; onChange: (v: string) => void }) {
  return (
    <fieldset className="segmented-field">
      <legend>{label}</legend>
      <div className="segmented" role="radiogroup" aria-label={label}>
        {Object.entries(options).map(([v, text]) => (
          <label key={v} className={value === v ? "is-on" : undefined}>
            <input type="radio" name={name} value={v} checked={value === v} onChange={() => onChange(v)} />
            <span>{text}</span>
          </label>
        ))}
      </div>
    </fieldset>
  );
}

/** ``keepalive`` : le réglage part même si la personne quitte la page aussitôt. */
function send(prefs: Preferences) {
  return api("/me/preferences", {
    method: "PUT",
    keepalive: true,
    body: JSON.stringify(Object.fromEntries(Object.entries(prefs).filter(([, v]) => v))),
  });
}

function Personalisation() {
  const qc = useQueryClient();
  const prefs = useQuery({ queryKey: ["preferences"], queryFn: () => api<Preferences>("/me/preferences") });
  const agents = useQuery({ ...agentsQuery, staleTime: 30_000 });
  const [notice, setNotice] = useState<{ tone: "ok" | "error"; text: string } | null>(null);
  const timer = useRef<number | undefined>(undefined);
  // Choix affiché à l'instant même du clic (l'aperçu suit), avant la réponse du serveur.
  const [draft, setDraft] = useState<Preferences | null>(null);
  // Un envoi à la fois, toujours le dernier état : deux envois croisés pourraient remettre l'ancien réglage.
  const waiting = useRef<Preferences | null>(null);
  const sending = useRef(false);
  useEffect(() => {
    const leave = () => {
      if (waiting.current) void send(waiting.current).catch(() => undefined);
      waiting.current = null;
    };
    window.addEventListener("pagehide", leave);
    return () => {
      window.removeEventListener("pagehide", leave);
      window.clearTimeout(timer.current);
    };
  }, []);
  if (!prefs.data) {
    return prefs.isError ? <LoadError onRetry={() => void prefs.refetch()} /> : <div className="settings-skeleton" aria-hidden />;
  }
  const current = draft ?? prefs.data;

  async function save(change: Partial<Preferences>) {
    waiting.current = { ...current, ...waiting.current, ...change };
    setDraft(waiting.current); // annulé si l'enregistrement échoue
    setNotice(null);
    if (sending.current) return; // l'envoi en cours prendra ce changement à son tour
    sending.current = true;
    try {
      while (waiting.current) {
        const next: Preferences = waiting.current;
        waiting.current = null;
        await send(next);
        qc.setQueryData(["preferences"], next);
      }
      setNotice({ tone: "ok", text: m.prefsSaved });
      window.clearTimeout(timer.current);
      timer.current = window.setTimeout(() => setNotice(null), 3500);
    } catch (err) {
      waiting.current = null;
      setDraft(qc.getQueryData<Preferences>(["preferences"]) ?? null);
      setNotice({ tone: "error", text: err instanceof ApiError ? err.message : t.errors.generic });
    } finally {
      sending.current = false;
    }
  }

  return (
    <>
      <section id="reglage-preferences" className="settings-card" aria-labelledby="prefs-title">
        <header className="settings-card-head">
          <h2 id="prefs-title">{m.prefsTitle}</h2>
          <p className="small muted">{m.prefsIntro}</p>
        </header>
        <div className="personal-grid">
          <div className="personal-controls">
            {STYLE_KEYS.map((key) => (
              <Segmented
                key={key}
                name={`pref-${key}`}
                label={p.styles[key].label}
                value={current[key] ?? ""}
                options={p.styles[key].options}
                onChange={(v) => void save({ [key]: v || null } as Partial<Preferences>)}
              />
            ))}
          </div>
          <LivePreview prefs={current} />
        </div>
        <div className="settings-notice" role="status">
          {notice && <span className={`notice-${notice.tone}`}>{notice.text}</span>}
        </div>
      </section>

      <section id="reglage-agent-defaut" className="settings-card" aria-labelledby="agent-title">
        <header className="settings-card-head">
          <h2 id="agent-title">{p.agentTitle}</h2>
          <p className="small muted">{p.agentIntro}</p>
        </header>
        {agents.data && agents.data.items.length === 0 ? (
          <p className="small muted">
            {p.agentNone} <Link to="/agents">{p.agentCreate}</Link>
          </p>
        ) : (
          <div className="agent-choice" role="radiogroup" aria-label={p.agentTitle}>
            <button type="button" role="radio" aria-checked={!current.agent} className="agent-option" onClick={() => void save({ agent: null })}>
              <span className="agent-option-none" aria-hidden>
                <IconBot />
              </span>
              <span>
                <strong>{p.agentDefault}</strong>
                <span className="small muted">{p.agentDefaultHint}</span>
              </span>
            </button>
            {agents.data?.items.map((x) => (
              <button key={x.id} type="button" role="radio" aria-checked={current.agent === x.id} className="agent-option" onClick={() => void save({ agent: x.id })}>
                <AgentAvatar icon={x.icon} color={x.color} size="sm" />
                <span>
                  <strong>{x.name}</strong>
                  {x.description && <span className="small muted">{x.description}</span>}
                </span>
              </button>
            ))}
          </div>
        )}
      </section>
    </>
  );
}

type SourceLite = { id: string; kind: string; status: string; enabled: boolean; documents: number };

function Connections() {
  const { can } = useAuth();
  const admin = can(...DOC_ADMIN);
  const asks = can(...CAN_ASK);
  const navigate = useNavigate();
  const sources = useQuery({
    queryKey: ["sources"],
    queryFn: () => api<{ items: SourceLite[] }>("/sources"),
    enabled: admin,
  });
  const counts: Record<string, { n: number; docs: number }> = {};
  for (const s of sources.data?.items ?? []) {
    const c = (counts[s.kind] ??= { n: 0, docs: 0 });
    c.n += 1;
    c.docs += s.documents;
  }
  return (
    <>
      {asks && <PersonalAccounts />}
      {admin && (
        <section className="settings-card" aria-labelledby="org-conn">
          <header className="settings-card-head with-action">
            <div>
              <h2 id="org-conn">{p.orgConnectors}</h2>
              <p className="small muted">{p.orgConnectorsAdmin}</p>
            </div>
            <Link className="btn small" to="/connecteurs">
              {p.manage}
            </Link>
          </header>
          <ul className="connector-rows">
            {CATALOG.map((e) => {
              const info = t.connectors.catalog[e.kind];
              const c = counts[e.kind];
              const soon = e.form === null;
              return (
                <li key={e.kind} className={soon ? "is-soon" : undefined}>
                  <ConnectorLogo kind={e.kind} size="md" />
                  <span className="connector-row-text">
                    <strong>{info.name}</strong>
                    <span className="small muted">
                      {c ? p.connectorStat(c.n, c.docs) : soon ? t.connectors.soon : info.desc}
                    </span>
                  </span>
                  {!soon && (
                    <button type="button" className="btn btn-ghost small" onClick={() => navigate(`/connecteurs?ajouter=${e.kind}`)} aria-label={info.add}>
                      {c ? p.addAnother : p.connect}
                    </button>
                  )}
                </li>
              );
            })}
          </ul>
        </section>
      )}
    </>
  );
}

function Appearance() {
  const [theme, setTheme] = useState<Theme>(readTheme);
  useEffect(() => {
    const sync = (e: Event) => setTheme((e as CustomEvent<Theme>).detail);
    window.addEventListener("urag-theme", sync);
    return () => window.removeEventListener("urag-theme", sync);
  }, []);
  const choose = (next: Theme) => applyTheme(next);
  return (
    <section id="reglage-theme" className="settings-card" aria-labelledby="theme-title">
      <header className="settings-card-head">
        <h2 id="theme-title">{p.themeTitle}</h2>
        <p className="small muted">{p.themeIntro}</p>
      </header>
      <div className="theme-choice" role="radiogroup" aria-label={p.themeTitle}>
        {(["system", "light", "dark"] as const).map((v) => (
          <button key={v} type="button" role="radio" aria-checked={theme === v} className={`theme-option theme-${v}`} onClick={() => choose(v)}>
            <span className="theme-mock" aria-hidden>
              <span className="mock-side" />
              <span className="mock-main">
                <span className="mock-line w60" />
                <span className="mock-bubble" />
                <span className="mock-line w80" />
                <span className="mock-line w40" />
              </span>
            </span>
            <span className="theme-label">{p.themes[v]}</span>
          </button>
        ))}
      </div>
    </section>
  );
}

/** Application Windows : l'état de Ragoria d'abord, puis les réglages de la fenêtre. */
function PcSection() {
  const { can } = useAuth();
  return (
    <>
      {can(...ORG_ADMIN) && <HealthCard />}
      <DesktopCard />
    </>
  );
}

function Security() {
  const { logout } = useAuth();
  const [message, setMessage] = useState<{ tone: "ok" | "error"; text: string } | null>(null);
  const [pending, setPending] = useState(false);
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const f = new FormData(form);
    const next = String(f.get("new_password") ?? "");
    if (next !== String(f.get("confirm") ?? "")) {
      setMessage({ tone: "error", text: m.mismatch });
      return;
    }
    setPending(true);
    setMessage(null);
    try {
      await api("/auth/password", { method: "POST", body: JSON.stringify({ current_password: f.get("current_password"), new_password: next }) });
      form.reset();
      setMessage({ tone: "ok", text: m.changed });
    } catch (err) {
      const text =
        err instanceof ApiError && err.status === 400
          ? m.wrongCurrent
          : err instanceof ApiError && err.status === 422
            ? err.message
            : err instanceof ApiError && err.status === 429
              ? t.login.tooMany
              : t.login.unavailable;
      setMessage({ tone: "error", text });
    } finally {
      setPending(false);
    }
  }
  return (
    <>
      {isDesktop() ? (
        <PcSection />
      ) : (
        <form id="reglage-mot-de-passe" className="settings-card form-grid" onSubmit={submit}>
          <header className="settings-card-head span-all">
            <h2>{m.changeTitle}</h2>
            <p className="small muted">{m.changeIntro}</p>
          </header>
          {message && (
            <div className={`alert alert-${message.tone} span-all`} role="status">
              {message.text}
            </div>
          )}
          <div className="field span-all">
            <label htmlFor="pw-current">{m.current}</label>
            <input className="input" id="pw-current" name="current_password" type="password" autoComplete="current-password" required />
          </div>
          <div className="field">
            <label htmlFor="pw-new">{m.next}</label>
            <input className="input" id="pw-new" name="new_password" type="password" autoComplete="new-password" required minLength={12} />
          </div>
          <div className="field">
            <label htmlFor="pw-confirm">{m.confirm}</label>
            <input className="input" id="pw-confirm" name="confirm" type="password" autoComplete="new-password" required minLength={12} />
          </div>
          <div>
            <button className="btn btn-primary" type="submit" disabled={pending}>
              {m.submit}
            </button>
          </div>
        </form>
      )}
      <section className="settings-card settings-row" aria-label={p.sessionTitle}>
        <div>
          <h2>{p.sessionTitle}</h2>
          <p className="small muted">{p.sessionIntro}</p>
        </div>
        <button className="btn" type="button" onClick={() => void logout()}>
          {t.nav.logout}
        </button>
      </section>
    </>
  );
}

/** Raccourcis du profil : chaque section résumée en une ligne, comme un sommaire vivant. */
function Shortcuts({ go }: { go: (id: SectionId) => void }) {
  const { can } = useAuth();
  const asks = can(...CAN_ASK);
  const prefs = useQuery({ queryKey: ["preferences"], queryFn: () => api<Preferences>("/me/preferences"), enabled: asks });
  const agents = useQuery({ ...agentsQuery, staleTime: 30_000, enabled: asks });
  const accounts = useAccounts(asks);
  const linked = [...new Set((accounts.data?.items ?? []).map((a) => t.kinds[a.service] ?? a.service))];
  const [theme, setTheme] = useState<Theme>(readTheme);
  useEffect(() => {
    const sync = (e: Event) => setTheme((e as CustomEvent<Theme>).detail);
    window.addEventListener("urag-theme", sync);
    return () => window.removeEventListener("urag-theme", sync);
  }, []);
  const agentName = agents.data?.items.find((x) => x.id === prefs.data?.agent)?.name ?? null;
  const rows: { id: SectionId; icon: ReactNode; summary: string }[] = [
    ...(asks ? [{ id: "personnalisation" as const, icon: <IconSparkle />, summary: prefs.data ? portrait(prefs.data, agentName) : "…" }] : []),
    { id: "connecteurs", icon: <IconSources />, summary: linked.length > 0 ? p.shortcutAccounts(linked.join(", ")) : p.shortcutConnectors },
    { id: "apparence", icon: <IconTheme />, summary: p.shortcutTheme(p.themes[theme]) },
    isDesktop() ? { id: "ordinateur", icon: <IconDesktop />, summary: p.shortcutPc } : { id: "securite", icon: <IconLock />, summary: p.shortcutSecurity },
  ];
  return (
    <ul className="shortcut-list" aria-label={p.shortcuts}>
      {rows.map((r) => (
        <li key={r.id}>
          <button type="button" onClick={() => go(r.id)}>
            <span className="shortcut-icon">{r.icon}</span>
            <span className="shortcut-text">
              <strong>{p.sections[r.id]}</strong>
              <span className="small muted">{r.summary}</span>
            </span>
            <span className="shortcut-chevron" aria-hidden>
              ›
            </span>
          </button>
        </li>
      ))}
    </ul>
  );
}

function Profile({ go }: { go: (id: SectionId) => void }) {
  const { me } = useAuth();
  const initials = (me?.display_name ?? "?")
    .split(/\s+/)
    .map((w) => w[0])
    .join("")
    .slice(0, 2)
    .toUpperCase();
  return (
    <>
    <section className="settings-card profile-card" aria-label={p.sections.profil}>
      <span className="profile-avatar" aria-hidden>
        {initials}
      </span>
      <div className="profile-text">
        <h2>{me?.display_name}</h2>
        <p className="muted">{me?.login}</p>
        <p className="small muted">{me?.organization}</p>
        <ul className="role-chips" aria-label={p.roles}>
          {(me?.roles ?? []).filter((r, _, all) => r !== "user" || all.length === 1).map((r) => (
            <li key={r}>{t.roles[r] ?? r}</li>
          ))}
        </ul>
        <AndroidServer />
      </div>
    </section>
    <Shortcuts go={go} />
    </>
  );
}

// ---------------------------------------------------------------- page

export function Settings() {
  const { can, me } = useAuth();
  const asks = can(...CAN_ASK);
  const [params, setParams] = useSearchParams();
  useSpotlight(sectionOf);
  const sections = useMemo(() => {
    const all: { id: SectionId; icon: ReactNode; show: boolean }[] = [
      { id: "profil", icon: <span className="nav-initial">{(me?.display_name ?? "?")[0]}</span>, show: true },
      { id: "personnalisation", icon: <IconSparkle />, show: asks },
      { id: "connecteurs", icon: <IconSources />, show: true },
      { id: "partage", icon: <IconShare />, show: asks },
      { id: "apparence", icon: <IconTheme />, show: true },
      { id: "securite", icon: <IconLock />, show: !isDesktop() },
      { id: "ordinateur", icon: <IconDesktop />, show: isDesktop() }, // la session Windows tient lieu de mot de passe
    ];
    return all.filter((s) => s.show);
  }, [asks, me?.display_name]);
  const wanted = (params.get("section") as SectionId | null) ??
    (params.get("connexion") || window.location.hash === "#drive" ? "connecteurs" : null) ??
    SECTION_OF[params.get("reglage") ?? ""] ??
    "profil";
  const section = sections.some((s) => s.id === wanted) ? wanted : "profil";

  const go = (id: SectionId) => {
    setParams(id === "profil" ? {} : { section: id }, { replace: true });
    window.scrollTo({ top: 0 });
  };

  return (
    <div className="page settings-page">
      <PageHead title={p.title} intro={p.intro} />
      <div className="settings-layout">
        <nav className="settings-nav" aria-label={p.title}>
          {sections.map((s) => (
            <button key={s.id} type="button" aria-current={section === s.id ? "page" : undefined} onClick={() => go(s.id)}>
              <span className="settings-nav-icon">{s.icon}</span>
              <span>{p.sections[s.id]}</span>
            </button>
          ))}
        </nav>
        <div className="settings-content" key={section}>
          <h2 className="visually-hidden">{p.sections[section]}</h2>
          {section === "profil" && <Profile go={go} />}
          {section === "personnalisation" && <Personalisation />}
          {section === "connecteurs" && <Connections />}
          {section === "partage" && <SharedLinks />}
          {section === "apparence" && <Appearance />}
          {(section === "securite" || section === "ordinateur") && <Security />}
        </div>
      </div>
    </div>
  );
}
