// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
import { TeamNote } from "./Assistance";
import { UpdateNote } from "./Updates";
import { DesktopEvents } from "./DesktopEvents";
import { DesktopOnlyNav } from "./DesktopOnly";
import { Dossi } from "./Dossi";
import { MENU_EVENT, useHelp } from "./Help";
import { VisitBar, VisitLeave } from "./Visit";
import { VISITE } from "../visite";
import { IndexingCard, IndexingPill, useIndexing } from "./Indexing";
import { InstallBanner } from "./InstallBanner";
import { TopProgress } from "./Loaders";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { NavLink, Outlet, useLocation, useNavigate, useSearchParams } from "react-router";
import { api, del } from "../api";
import { AUDIT, CAN_ASK, DOC_ADMIN, ORG_ADMIN, useAuth } from "../auth";
import { t } from "../i18n";
import { myDocumentsQuery } from "../pages/MyDocuments";
import { applyTheme, nextTheme, readTheme, type Theme } from "../theme";
import { BrandWordmark } from "./ThemedLogo";
import { watchTables } from "../tableLabels";
import { summaryQuery } from "../tasks";
import type { AgentChip } from "../agents";
import { AgentAvatar } from "./AgentAvatar";
import {
  IconAdmin,
  IconAudit,
  IconBot,
  IconChevron,
  IconDashboard,
  IconDocuments,
  IconEdit,
  IconLogout,
  IconManage,
  IconMenu,
  IconPlus,
  IconSearch,
  IconSidebar,
  IconSources,
  IconTasks,
  IconTheme,
  IconTrash,
  IconUpload,
} from "./icons";

const a = t.assistant;
const COLLAPSE_KEY = "urag.sidebar";

const MANAGE_KEY = "ragoria.menu-gestion";
type NavItem = { to: string; label: string; icon: ReactNode; show: boolean; badge?: number; fresh?: boolean };

/** Groupe « Gestion » : replié tant qu'on ne l'a pas ouvert soi-même. */
function readManage(): boolean {
  try {
    return localStorage.getItem(MANAGE_KEY) === "1";
  } catch {
    return false;
  }
}

type ConversationSummary = { id: string; title: string | null; updated_at: string; agent?: AgentChip | null };

/** Rejoue l'animation de l'icône cliquée (retracé à la craie + mouvement propre, voir .clic dans styles.css). */
export function animer(e: { currentTarget: Element }) {
  const el = e.currentTarget.querySelector(".ico") ?? e.currentTarget;
  el.classList.remove("clic");
  void (el as HTMLElement).offsetWidth; // relance l'animation même sur des clics répétés
  el.classList.add("clic");
}

function readCollapsed(): boolean {
  try {
    return localStorage.getItem(COLLAPSE_KEY) === "collapsed";
  } catch {
    return false;
  }
}

function initials(name: string | undefined): string {
  return (name ?? "?")
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((w) => w[0]!.toUpperCase())
    .join("");
}

/** Groupe « Aujourd'hui », « Hier », « 7 derniers jours »… d'après la date de la dernière activité. */
export function groupOf(date: string, now = new Date()): string {
  const start = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime();
  const at = new Date(date).getTime();
  const day = 86_400_000;
  if (at >= start) return "today";
  if (at >= start - day) return "yesterday";
  if (at >= start - 7 * day) return "week";
  if (at >= start - 30 * day) return "month";
  return "older";
}

/** Sous le nom : le rôle le plus large seulement ; la liste entière est dans les Paramètres. */
function mainRole(roles: string[]): string {
  const main = ["super_admin", "org_admin", "doc_admin", "auditor", "user"].find((r) => roles.includes(r)) ?? roles[0];
  return main ? (t.roles[main] ?? main) : "";
}

export function Layout() {
  const { me, logout, can } = useAuth();
  const [theme, setTheme] = useState<Theme>(readTheme);
  useEffect(() => {
    const sync = (e: Event) => setTheme((e as CustomEvent<Theme>).detail);
    window.addEventListener("urag-theme", sync);
    return () => window.removeEventListener("urag-theme", sync);
  }, []);
  const [collapsed, setCollapsed] = useState(readCollapsed);
  const [drawer, setDrawer] = useState(false);
  const location = useLocation();
  const navigate = useNavigate();
  // La visite de l'administration (ADR-0115) ne montre que les écrans de gestion.
  const asks = can(...CAN_ASK) && !VISITE;

  // « Mes documents » (ADR-0038) : lien affiché seulement si la fonction est ouverte (ou des dépôts existent).
  const uploads = useQuery({ ...myDocumentsQuery, enabled: asks, staleTime: 60_000 });
  // Démonstration publique (ADR-0047) : réservé à l'administrateur, montré grisé aux autres.
  const desktopOnly = !!me?.demo && !can(...ORG_ADMIN);
  // Tâches (ADR-0062) : pastille du nombre de tâches qui m'attendent, point si certaines sont nouvelles.
  const taskSummary = useQuery({ ...summaryQuery, enabled: asks });
  const links: NavItem[] = [
    {
      to: "/taches",
      label: t.nav.tasks,
      icon: <IconTasks />,
      show: asks,
      badge: taskSummary.data?.open,
      fresh: !!taskSummary.data?.unseen,
    },
    { to: "/agents", label: t.nav.agents, icon: <IconBot />, show: asks },
    {
      to: "/mes-documents",
      label: t.nav.myDocuments,
      icon: <IconUpload />,
      // L'administrateur le voit toujours : il peut ouvrir le dépôt depuis cette page.
      show: asks && !!uploads.data && (uploads.data.enabled || uploads.data.used > 0 || (can(...ORG_ADMIN) && !me?.demo)),
    },
  ].filter((l) => l.show);
  // Tout ce qui sert à gérer l'installation, rangé à part : le menu de tous les jours reste court.
  const managing: NavItem[] = [
    { to: "/tableau-de-bord", label: t.nav.dashboard, icon: <IconDashboard />, show: can(...DOC_ADMIN) },
    { to: "/connecteurs", label: t.nav.sources, icon: <IconSources />, show: can(...DOC_ADMIN) && !desktopOnly },
    { to: "/documents", label: t.nav.documents, icon: <IconDocuments />, show: can(...DOC_ADMIN) },
    { to: "/renommage", label: t.nav.renaming, icon: <IconEdit />, show: can(...DOC_ADMIN) && !desktopOnly },
    { to: "/journal", label: t.nav.audit, icon: <IconAudit />, show: can(...AUDIT) },
    { to: "/administration", label: t.nav.admin, icon: <IconAdmin />, show: can(...ORG_ADMIN) },
  ].filter((l) => l.show);

  const onManaged = managing.some((l) => location.pathname.startsWith(l.to));
  const [manage, setManage] = useState(readManage);
  const manageOpen = manage || onManaged || links.length === 0;
  function toggleManage() {
    const next = !manage;
    setManage(next);
    try {
      localStorage.setItem(MANAGE_KEY, next ? "1" : "0");
    } catch {
      // préférence non retenue
    }
  }

  // Indexation visible partout ; le lien mène à la liste que l'utilisateur peut consulter.
  const indexing = useIndexing(asks);
  const indexingTo = can(...DOC_ADMIN) ? "/documents" : "/mes-documents";

  useEffect(() => setDrawer(false), [location.pathname, location.search]);

  // Dossi montre un endroit du menu (ADR-0143) : le menu s'ouvre, et le groupe « Gestion » avec lui.
  const help = useHelp();
  useEffect(() => {
    const reveal = (e: Event) => {
      const target = (e as CustomEvent<string>).detail;
      if (managing.some((l) => target.includes(`"${l.to}"`))) setManage(true);
      const inMenu = target.startsWith(".sidebar") || !!document.querySelector(target)?.closest(".sidebar");
      setDrawer(inMenu);
      if (inMenu) setCollapsed(false);
    };
    window.addEventListener(MENU_EVENT, reveal);
    return () => window.removeEventListener(MENU_EVENT, reveal);
  });
  const mainRef = useRef<HTMLElement>(null);
  useEffect(() => (mainRef.current ? watchTables(mainRef.current) : undefined), []);

  function toggleTheme() {
    const next = nextTheme(theme);
    applyTheme(next);
    setTheme(next);
  }

  function toggleCollapsed() {
    const next = !collapsed;
    setCollapsed(next);
    try {
      localStorage.setItem(COLLAPSE_KEY, next ? "collapsed" : "open");
    } catch {
      // préférence non retenue
    }
  }

  function newConversation() {
    navigate("/", { state: { fresh: Date.now() } });
  }

  useEffect(() => {
    if (!asks) return;
    function onKey(e: KeyboardEvent) {
      if ((e.ctrlKey || e.metaKey) && e.shiftKey && e.key.toLowerCase() === "o") {
        e.preventDefault();
        navigate("/", { state: { fresh: Date.now() } });
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [asks, navigate]);

  const brand = (
    <div className="brand">
      <div className="brand-text">
        <BrandWordmark alt={t.product} />
        {/* Le nom de l'organisation sous la marque, sauf s'il la répète (« Ragoria » sous « RAGORIA »). */}
        {me?.organization && me.organization.trim().toLowerCase() !== t.product.toLowerCase() && (
          <div className="brand-tag">{me.organization}</div>
        )}
      </div>
    </div>
  );

  const navLink = (l: NavItem) => (
    <NavLink key={l.to} to={l.to} title={l.label} onClick={animer}>
      {/* Enveloppe animée : la classe du lien est réécrite par le routeur à chaque navigation. */}
      <i className="ico" data-icon={l.to.slice(1)}>{l.icon}</i>
      <span>{l.label}</span>
      {!!l.badge && (
        <b className={`nav-badge ${l.fresh ? "is-fresh" : ""}`} aria-label={t.nav.tasksBadge(l.badge, !!l.fresh)}>
          {l.badge > 99 ? "99+" : l.badge}
        </b>
      )}
    </NavLink>
  );

  return (
    <div className={`shell ${collapsed ? "collapsed" : ""} ${drawer ? "drawer" : ""} ${help.open ? "with-aide" : ""}`}>
      <TopProgress />
      <header className="topbar">
        <button className="icon-btn" type="button" aria-label={t.nav.menu} onClick={() => setDrawer(true)}>
          <IconMenu />
        </button>
        {brand}
        <IndexingPill state={indexing} to={indexingTo} />
        {!VISITE && (
          <button className="icon-btn help-top" type="button" aria-label={t.aide.open} title={t.aide.openTitle} aria-expanded={help.open} onClick={help.toggle}>
            <Dossi face still />
          </button>
        )}
        {asks && (
          <button className="icon-btn" type="button" aria-label={a.newConversation} title={a.newConversation} onClick={newConversation}>
            <IconPlus />
          </button>
        )}
      </header>
      <div className="scrim" onClick={() => setDrawer(false)} aria-hidden />
      <aside className="sidebar" aria-label={t.nav.menu}>
        <div className="sb-head">
          {brand}
          <button
            className="icon-btn sb-collapse"
            type="button"
            onClick={(e) => { animer(e); toggleCollapsed(); }}
            data-icon="sidebar"
            aria-label={collapsed ? t.nav.expand : t.nav.collapse}
            title={collapsed ? t.nav.expand : t.nav.collapse}
          >
            <IconSidebar />
          </button>
        </div>
        {asks && (
          <button className="sb-new" type="button" onClick={(e) => { animer(e); newConversation(); }} data-icon="new" title={`${a.newConversation} (Ctrl+Maj+O)`}>
            <IconPlus />
            <span>{a.newConversation}</span>
            <span className="kbd">Ctrl ⇧ O</span>
          </button>
        )}
        <div className="sb-scroll">
          {links.length + managing.length > 0 && (
            <nav className="nav" aria-label="Navigation principale">
              {links.map(navLink)}
              {managing.length > 0 && links.length > 0 && (
                <button
                  type="button"
                  className="nav-group"
                  aria-expanded={manageOpen}
                  aria-controls="nav-gestion"
                  title={t.nav.manage}
                  onClick={toggleManage}
                >
                  <i className="ico">
                    <IconManage />
                  </i>
                  <span>{t.nav.manage}</span>
                  <i className="nav-chevron" aria-hidden>
                    <IconChevron />
                  </i>
                </button>
              )}
              {managing.length > 0 && manageOpen && (
                <div id="nav-gestion" className={links.length ? "nav-sub" : "nav"}>
                  {managing.map(navLink)}
                </div>
              )}
            </nav>
          )}
          {desktopOnly && <DesktopOnlyNav />}
          {asks && <History />}
        </div>
        <IndexingCard state={indexing} to={indexingTo} />
        {!VISITE && (
          <button className="help-open" type="button" title={t.aide.openTitle} aria-expanded={help.open} onClick={help.toggle}>
            <Dossi face still />
            <span>{t.aide.open}</span>
          </button>
        )}
        <div className="sb-foot">
          {VISITE ? (
            <VisitLeave />
          ) : (
            <NavLink className="user-card" to="/parametres" title={t.nav.account}>
              <span className="avatar" aria-hidden>
                {initials(me?.display_name)}
              </span>
              <span className="user-text">
                <span className="user-name">{me?.display_name}</span>
                <span className="user-org">{mainRole(me?.roles ?? [])}</span>
              </span>
            </NavLink>
          )}
          <div className="foot-actions">
            <span className={`badge ${me?.ai_mode === "local_only" ? "badge-ok" : "badge-warn"}`} title="Politique d'IA de l'organisation">
              <span className="dot" />
              {t.aiMode[me?.ai_mode ?? "local_only"]}
            </span>
            <button className="icon-btn" type="button" onClick={(e) => { animer(e); toggleTheme(); }} data-icon="theme" title={`${t.nav.theme} (${t.nav.themes[theme]})`} aria-label={t.nav.theme}>
              <IconTheme />
            </button>
            {!VISITE && (
              <button className="icon-btn" type="button" onClick={(e) => { animer(e); void logout(); }} data-icon="logout" title={t.nav.logout} aria-label={t.nav.logout}>
                <IconLogout />
              </button>
            )}
          </div>
        </div>
      </aside>
      <main className="main" ref={mainRef}>
        {/* Invitation à installer : sur l'accueil seulement, où elle ne cache rien (ADR-0048). */}
        {location.pathname === "/" && !new URLSearchParams(location.search).get("c") && <InstallBanner />}
        <DesktopEvents />
        {VISITE && <VisitBar />}
        {!VISITE && <UpdateNote />}
        {!VISITE && <TeamNote />}
        <Outlet />
      </main>
      {!VISITE && help.view}
    </div>
  );
}

function History() {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const location = useLocation();
  const [params] = useSearchParams();
  const current = location.pathname === "/" ? params.get("c") : null;
  const [search, setSearch] = useState("");
  const [query, setQuery] = useState("");
  const [renaming, setRenaming] = useState<string | null>(null);
  const renameCancelled = useRef(false);
  useEffect(() => {
    const timer = setTimeout(() => setQuery(search.trim()), 300);
    return () => clearTimeout(timer);
  }, [search]);
  const history = useQuery({
    queryKey: ["conversations", query],
    queryFn: () => api<{ items: ConversationSummary[] }>(`/conversations${query ? `?q=${encodeURIComponent(query)}` : ""}`),
  });

  async function rename(id: string, title: string) {
    setRenaming(null);
    const value = title.trim();
    if (!value) return;
    try {
      await api(`/conversations/${id}`, { method: "PATCH", body: JSON.stringify({ title: value }) });
    } catch {
      window.alert(a.actionFailed);
    }
    void queryClient.invalidateQueries({ queryKey: ["conversations"] });
  }

  async function remove(id: string, title: string) {
    if (!window.confirm(a.confirmDelete(title || a.untitled))) return;
    try {
      await del(`/conversations/${id}`);
      if (id === current) navigate("/", { state: { fresh: Date.now() } });
    } catch {
      window.alert(a.actionFailed);
    }
    void queryClient.invalidateQueries({ queryKey: ["conversations"] });
  }

  const items = history.data?.items ?? [];
  const groups: [string, ConversationSummary[]][] = [];
  for (const c of items) {
    const g = groupOf(c.updated_at);
    const last = groups[groups.length - 1];
    if (last && last[0] === g) last[1].push(c);
    else groups.push([g, [c]]);
  }

  return (
    <section aria-label={a.history} data-tour="history">
      <p className="sb-label">{t.nav.conversations}</p>
      {/* Rien à chercher tant qu'aucune conversation n'existe : une personne qui arrive n'a pas à se demander à quoi sert ce champ. */}
      {(search || query || items.length > 0) && (
        <label className="history-search">
          <IconSearch />
          <input
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder={a.searchHistory}
            aria-label={a.searchHistory}
            maxLength={200}
          />
        </label>
      )}
      <nav className="history-list" aria-label={a.history}>
        {history.data && items.length === 0 && <p className="small muted history-empty">{query ? a.noMatch : a.noHistory}</p>}
        {groups.map(([group, list]) => (
          <div key={group} className="history-group">
            <p className="sb-label">{a.groups[group]}</p>
            {list.map((c) =>
              renaming === c.id ? (
                <input
                  key={c.id}
                  className="history-rename"
                  aria-label={a.renameLabel}
                  defaultValue={c.title ?? ""}
                  maxLength={200}
                  autoFocus
                  onBlur={(e) => {
                    // Échap annule : le champ qui disparaît ne doit pas enregistrer le titre en cours de saisie.
                    if (renameCancelled.current) renameCancelled.current = false;
                    else void rename(c.id, e.currentTarget.value);
                  }}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") e.currentTarget.blur();
                    if (e.key === "Escape") {
                      e.preventDefault(); // la conversation en cours n'est pas arrêtée
                      renameCancelled.current = true;
                      setRenaming(null);
                    }
                  }}
                />
              ) : (
                <div key={c.id} className="history-row">
                  <button
                    type="button"
                    className="history-item"
                    aria-current={c.id === current ? "page" : undefined}
                    title={c.title || a.untitled}
                    onClick={() => navigate(`/?c=${c.id}`)}
                  >
                    {c.agent && <AgentAvatar icon={c.agent.icon} color={c.agent.color} size="xs" title={t.agents.agentOf(c.agent.name)} />}
                    <span className="history-text">{c.title || a.untitled}</span>
                  </button>
                  <div className="history-actions">
                    <button type="button" title={a.rename} aria-label={`${a.rename} : ${c.title || a.untitled}`} onClick={() => setRenaming(c.id)}>
                      <IconEdit />
                    </button>
                    <button
                      type="button"
                      title={a.deleteConversation}
                      aria-label={`${a.deleteConversation} : ${c.title || a.untitled}`}
                      onClick={() => void remove(c.id, c.title ?? "")}
                    >
                      <IconTrash />
                    </button>
                  </div>
                </div>
              ),
            )}
          </div>
        ))}
      </nav>
    </section>
  );
}
