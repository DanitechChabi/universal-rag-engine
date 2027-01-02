// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
import { SharingSettings } from "../components/ShareLink";
import { IconChevron, IconKey, IconPower } from "../components/icons";
import { MoreMenu } from "../components/MoreMenu";
import { PageHead } from "../components/PageHead";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useSearchParams } from "react-router";
import { api, del, post, put } from "../api";
import { useAuth } from "../auth";
import { formatDate, Status, Why } from "../components/ui";
import { IconFolder, SPACE_ICONS } from "../components/icons";
import { HealthCard } from "../components/HealthCard";
import { desktop as pc, isDesktop } from "../desktop";
import { t } from "../i18n";
import { AdminAI } from "./AdminAI";
import { EnterpriseSso, ScimCard, type OidcProvider } from "../components/Enterprise";
import { SettingsSearch, useSpotlight } from "../components/SettingsSearch";
import { ADMIN_TABS, FAMILIES } from "../settingsIndex";
import { ConnectorLogo } from "../components/Connectors";
import { LicenseShop } from "../components/LicenseShop";
import { ApiKeys } from "../components/ApiKeys";
import { Assistance } from "../components/Assistance";

const m = t.admin;
const ROLES = ["user", "doc_admin", "org_admin", "auditor"];

type User = {
  id: string;
  login: string;
  display_name: string;
  status: string;
  roles: string[];
  managed_by?: "scim" | null;
  sso?: boolean;
};
type Space = {
  id: string;
  name: string;
  kind: string;
  description: string | null;
  sources: number;
  grants: { principal_type: string; principal_id: string; name: string }[];
};
const SPACE_KINDS = ["general", "equipe", "client", "projet"] as const;
type Identity = {
  id: string;
  kind: "user" | "group";
  external_id: string;
  display_name: string | null;
  login: string | null;
  email: string | null;
  memberships: number;
  link: { user_id: string; login: string; verified: boolean } | null;
};
type Job = { id: number; kind: string; status: string; attempts: number; last_error: string | null; created_at: string; finished_at: string | null };

function useNotice() {
  const [notice, setNotice] = useState<{ tone: "ok" | "error"; text: string } | null>(null);
  const view = notice && (
    <div className={`alert alert-${notice.tone}`} role="status">
      {notice.text}
    </div>
  );
  return { view, ok: (text: string) => setNotice({ tone: "ok", text }), error: (e: Error) => setNotice({ tone: "error", text: e.message }) };
}

export function Admin() {
  const [params, setParams] = useSearchParams();
  const tab = params.get("onglet") ?? "utilisateurs";
  const [choosing, setChoosing] = useState(false);
  useSpotlight();
  // Chaque réglage a une seule place : quatre familles, dans l'ordre où l'on s'en sert (ADR-0057).
  const current = ADMIN_TABS.find((x) => x.id === tab);
  return (
    <div className="page">
      <PageHead title={t.nav.admin} intro={m.intro}>
        <SettingsSearch />
      </PageHead>
      <div className="admin-layout">
      <div className={`admin-nav${choosing ? " is-open" : ""}`} data-family={current?.family}>
        {/* Téléphone : la section ouverte tient sur une ligne ; un appui montre toutes les autres, rangées. */}
        <button type="button" className="admin-switch" aria-expanded={choosing} onClick={() => setChoosing(!choosing)}>
          <span className="reglages-dot" />
          <span className="admin-switch-text">
            <small>{m.section}</small>
            {current ? m.tabs[current.key] : t.nav.admin}
          </span>
          <IconChevron />
        </button>
        <div className="tablist" role="tablist" aria-label={t.nav.admin} aria-orientation="vertical">
          {FAMILIES.filter((f) => ADMIN_TABS.some((x) => x.family === f.id)).map((f) => (
            <div key={f.id} role="presentation" className="tab-group" data-family={f.id}>
              <span className="tab-group-label" aria-hidden>
                <span className="reglages-dot" />
                {f.label}
              </span>
              <div role="presentation" className="tab-group-tabs">
                {ADMIN_TABS.filter((x) => x.family === f.id).map((x) => (
                  <button
                    key={x.id}
                    role="tab"
                    type="button"
                    aria-selected={tab === x.id}
                    className="tab"
                    onClick={() => {
                      setChoosing(false);
                      setParams({ onglet: x.id });
                    }}
                  >
                    {m.tabs[x.key]}
                  </button>
                ))}
              </div>
            </div>
          ))}
        </div>
      </div>
      <div className="admin-body">
      {current && (
        <p className="tab-help" key={tab}>
          {m.tabHelp[current.key]}
        </p>
      )}
      {tab === "utilisateurs" && <Users />}
      {tab === "groupes" && <Groups />}
      {tab === "correspondances" && <Identities />}
      {tab === "connexion" && (
        <>
          <SignInProviders />
          {!isDesktop() && <MailCard />}
          {!isDesktop() && <ConnectorApps />}
          {!isDesktop() && <ScimCard />}
          <RecoverySettings />
        </>
      )}
      {tab === "espaces" && <Spaces />}
      {tab === "parametres" && (
        <>
          <UploadSettings />
          <SharingSettings />
          <RetentionSettings />
        </>
      )}
      {tab === "ia" && <AdminAI answers={<RagSettings />} />}
      {tab === "taches" && <Jobs />}
      {tab === "sauvegardes" && <Backups />}
      {tab === "licence" && <License />}
      {tab === "api" && <ApiKeys />}
      {tab === "assistance" && <Assistance />}
      </div>
      </div>
    </div>
  );
}

function Users() {
  const { me } = useAuth();
  const qc = useQueryClient();
  const notice = useNotice();
  const users = useQuery({ queryKey: ["users"], queryFn: () => api<{ items: User[] }>("/users") });
  const refresh = () => qc.invalidateQueries({ queryKey: ["users"] });
  const patch = useMutation({
    mutationFn: ({ id, body }: { id: string; body: object }) => api(`/users/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
    onSuccess: () => void refresh(),
    onError: notice.error,
  });
  const [issued, setIssued] = useState<{ login: string; code: string; expires_at: string } | null>(null);
  const issue = useMutation({
    mutationFn: (u: User) =>
      post<{ code: string; expires_at: string }>(`/users/${u.id}/password-reset`).then((r) => ({ ...r, login: u.login })),
    onSuccess: (r) => setIssued(r),
    onError: notice.error,
  });
  const mailOn = useQuery({ queryKey: ["mail"], queryFn: () => api<MailSettings>("/admin/mail") }).data?.active != null;
  const create = useMutation({
    mutationFn: (body: { email: string | null }) =>
      post<{ id: string; welcome?: string }>("/users", body).then((r) => ({ ...r, email: body.email })),
    onSuccess: (r) => {
      const said = m.welcomeResult[r.welcome ?? "off"] ?? m.userCreated;
      notice.ok(typeof said === "function" ? said(r.email ?? "") : said);
      void refresh();
    },
    onError: notice.error,
  });

  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    const password = String(f.get("password") ?? "");
    create.mutate({
      login: f.get("login"),
      display_name: f.get("display_name"),
      email: (f.get("email") as string) || null,
      ...(password ? { password } : {}),
      roles: ROLES.filter((r) => f.get(`role-${r}`)),
      send_welcome: f.get("send_welcome") === "on",
    } as { email: string | null });
    e.currentTarget.reset();
  }

  return (
    <>
      {notice.view}
      {issued && (
        <div className="card card-pad code-card" role="status">
          <h2>{m.codeFor(issued.login)}</h2>
          <p className="code-value mono">{issued.code}</p>
          <p className="small muted">
            {m.codeUntil(new Date(issued.expires_at).toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" }))}
          </p>
          <button className="btn btn-ghost small" type="button" onClick={() => setIssued(null)}>
            {m.close}
          </button>
        </div>
      )}
      <div id="reglage-comptes" className="card table-wrap">
        <table className="table">
          <thead>
            <tr>
              <th>{m.name}</th>
              <th>{m.roles}</th>
              <th>{m.status}</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {users.data?.items.map((u) => (
              <tr key={u.id}>
                <td>
                  <span className="user-name-cell">
                    <strong>{u.display_name}</strong>
                    {u.managed_by === "scim" && (
                      <span className="badge badge-accent" title={t.enterprise.badgeScimHint}>
                        {t.enterprise.badgeScim}
                      </span>
                    )}
                    {u.sso && (
                      <span className="badge" title={t.enterprise.badgeSsoHint}>
                        {t.enterprise.badgeSso}
                      </span>
                    )}
                  </span>
                  <div className="small muted mono">{u.login}</div>
                </td>
                <td>
                  <div className="checks">
                    {ROLES.map((r) => (
                      <label key={r} className="check">
                        <input
                          type="checkbox"
                          checked={u.roles.includes(r)}
                          disabled={patch.isPending || (u.id === me?.user_id && r === "org_admin")}
                          onChange={(e) => {
                            const on = e.target.checked;
                            const who = u.display_name || u.login;
                            if (r === "org_admin" && !window.confirm(on ? m.confirmGrantAdmin(who) : m.confirmRevokeAdmin(who))) return;
                            patch.mutate({ id: u.id, body: { roles: on ? [...u.roles, r] : u.roles.filter((x) => x !== r) } });
                          }}
                        />
                        {t.roles[r]}
                      </label>
                    ))}
                  </div>
                </td>
                <td>
                  <Status value={u.status === "active" ? "active" : "disabled"} />
                </td>
                <td>
                  <div className="row-actions">
                    {u.id !== me?.user_id && (
                      <MoreMenu
                        label={u.display_name || u.login}
                        items={[
                          { label: m.issueCode, icon: <IconKey />, disabled: issue.isPending, onSelect: () => issue.mutate(u) },
                          {
                            label: u.status === "active" ? m.disable : m.enable,
                            icon: <IconPower />,
                            danger: u.status === "active",
                            onSelect: () => {
                              const off = u.status === "active";
                              if (off && !window.confirm(m.confirmDisable(u.display_name || u.login))) return;
                              patch.mutate({ id: u.id, body: { status: off ? "disabled" : "active" } });
                            },
                          },
                        ]}
                      />
                    )}
                </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <form id="reglage-nouvel-utilisateur" className="card card-pad form-grid" onSubmit={submit}>
        <h2 className="span-all">{m.newUser}</h2>
        <div className="field">
          <label htmlFor="nu-login">{m.login}</label>
          <input className="input" id="nu-login" name="login" required minLength={2} autoComplete="off" />
        </div>
        <div className="field">
          <label htmlFor="nu-name">{m.name}</label>
          <input className="input" id="nu-name" name="display_name" required />
        </div>
        <div className="field">
          <label htmlFor="nu-email">{m.email}</label>
          <input className="input" id="nu-email" name="email" type="email" />
        </div>
        <div className="field">
          <label htmlFor="nu-password">{mailOn ? m.passwordOptional : m.password}</label>
          <input className="input" id="nu-password" name="password" type="password" required={!mailOn} minLength={12} autoComplete="new-password" />
        </div>
        {mailOn && (
          <label className="check span-all">
            <input type="checkbox" name="send_welcome" defaultChecked /> {m.sendWelcome}
          </label>
        )}
        <div className="checks span-all">
          {ROLES.map((r) => (
            <label key={r} className="check">
              <input type="checkbox" name={`role-${r}`} defaultChecked={r === "user"} />
              {t.roles[r]}
            </label>
          ))}
        </div>
        <div>
          <button className="btn btn-primary" type="submit" disabled={create.isPending}>
            {m.create}
          </button>
        </div>
      </form>
    </>
  );
}

function RecoverySettings() {
  const notice = useNotice();
  const qc = useQueryClient();
  const current = useQuery({
    queryKey: ["recovery"],
    queryFn: () => api<{ enabled: boolean; help: string | null }>("/admin/settings/recovery"),
  });
  const save = useMutation({
    mutationFn: (body: object) => put("/admin/settings/recovery", body),
    onSuccess: () => {
      notice.ok(m.recoverySaved);
      void qc.invalidateQueries({ queryKey: ["recovery"] });
    },
    onError: notice.error,
  });
  if (!current.data) return null;
  return (
    <form
      id="reglage-recuperation" className="card card-pad form-grid"
      onSubmit={(e) => {
        e.preventDefault();
        const f = new FormData(e.currentTarget);
        save.mutate({ enabled: Boolean(f.get("enabled")), help: String(f.get("help") ?? "") || null });
      }}
    >
      <h2 className="span-all">{m.recoveryTitle}</h2>
      <p className="small muted span-all">{m.recoveryIntro}</p>
      {notice.view}
      <label className="check span-all">
        <input type="checkbox" name="enabled" defaultChecked={current.data.enabled} />
        {m.recoveryEnabled}
        <Why {...m.why.recovery} />
      </label>
      <div className="field span-all">
        <label htmlFor="rc-help">{m.recoveryHelp}</label>
        <input className="input" id="rc-help" name="help" maxLength={300} defaultValue={current.data.help ?? ""} />
      </div>
      <div>
        <button className="btn btn-primary" type="submit" disabled={save.isPending}>
          {m.save}
        </button>
      </div>
    </form>
  );
}

type OAuthProvider = {
  provider: "google" | "github";
  enabled: boolean;
  client_id: string;
  has_secret: boolean;
  allowed_domains: string[];
  redirect_uri: string;
  drive_personal: boolean | null;
  drive_redirect_uri: string | null;
  jit?: boolean | null;
};

function SignInProviders() {
  const list = useQuery({
    queryKey: ["oauth-providers"],
    queryFn: () => api<{ items: (OAuthProvider | OidcProvider)[] }>("/admin/auth/providers"),
  });
  // L'annuaire d'entreprise (ADR-0064) passe en premier : c'est la connexion des organisations.
  const oidc = list.data?.items.find((p): p is OidcProvider => p.provider === "oidc");
  return (
    <>
      {oidc && !isDesktop() && <EnterpriseSso provider={oidc} />}
      <p className="small muted">{isDesktop() ? m.oauthIntroDesktop : m.oauthIntro}</p>
      {list.data?.items
        .filter((p): p is OAuthProvider => p.provider !== "oidc")
        .filter((p) => !isDesktop() || p.provider === "google")
        .map((p) => <ProviderCard key={p.provider} provider={p} />)}
    </>
  );
}

function ProviderCard({ provider: p }: { provider: OAuthProvider }) {
  const desktop = isDesktop();
  const notice = useNotice();
  const qc = useQueryClient();
  const name = p.provider === "google" ? "Google" : "GitHub";
  const save = useMutation({
    mutationFn: (body: object) => put(`/admin/auth/providers/${p.provider}`, body),
    onSuccess: () => {
      notice.ok(m.oauthSaved(name));
      void qc.invalidateQueries({ queryKey: ["oauth-providers"] });
    },
    onError: notice.error,
  });
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    const secret = String(f.get("client_secret") ?? "").trim();
    save.mutate({
      enabled: f.get("enabled") === "on",
      client_id: String(f.get("client_id") ?? ""),
      ...(secret ? { client_secret: secret } : {}),
      allowed_domains: String(f.get("allowed_domains") ?? "")
        .split(/[\s,;]+/)
        .filter(Boolean),
      drive_personal: f.get("drive_personal") === "on",
      ...(p.provider === "google" ? { jit: f.get("jit") === "on" } : {}),
    });
    e.currentTarget.reset();
  }
  return (
    <section id={`reglage-${p.provider}`} className="card card-pad stack" aria-label={name}>
      {notice.view}
      <div className="page-head">
        <h2>{name}</h2>
        <span className={`badge ${p.enabled ? "badge-ok" : ""}`}>{p.enabled ? m.oauthOn : m.oauthOff}</span>
      </div>
      <p className="small muted">
        {desktop ? m.oauthHelpGoogleDesktop : p.provider === "google" ? m.oauthHelpGoogle : m.oauthHelpGithub}
      </p>
      {!desktop && (
        <div className="field">
          <span>{m.oauthRedirect}</span>
          <code className="mono code-inline">{p.redirect_uri}</code>
        </div>
      )}
      <form className="form-grid" onSubmit={submit} key={`${p.client_id}-${p.enabled}-${p.allowed_domains.join()}-${p.drive_personal}-${p.jit}`}>
        <label className="field">
          <span>{m.oauthClientId(name)}</span>
          <input className="input" name="client_id" defaultValue={p.client_id} maxLength={300} autoComplete="off" />
        </label>
        <label className="field">
          <span>{m.oauthSecret}</span>
          <input
            className="input"
            name="client_secret"
            type="password"
            autoComplete="new-password"
            maxLength={500}
            placeholder={p.has_secret ? m.oauthSecretKept : ""}
          />
        </label>
        {!desktop && (
          <label className="field span-all">
            <span>{m.oauthDomains}</span>
            <input className="input" name="allowed_domains" defaultValue={p.allowed_domains.join(", ")} placeholder="cabinet.exemple.org" />
          </label>
        )}
        {!desktop && (
          <label className="check span-all">
            <input type="checkbox" name="enabled" defaultChecked={p.enabled} /> {m.oauthEnable(name)}
          </label>
        )}
        {p.provider === "google" && !desktop && (
          <div className="field span-all">
            <label className="check">
              <input type="checkbox" name="jit" defaultChecked={Boolean(p.jit)} /> {m.oauthJit} <Why {...m.why.jit} />
            </label>
            <span className="small muted">{m.oauthJitHelp}</span>
          </div>
        )}
        {p.provider === "google" && (
          <div className="field span-all">
            <label className="check">
              <input type="checkbox" name="drive_personal" defaultChecked={Boolean(p.drive_personal)} /> {m.drivePersonal} <Why {...m.why.drive} />
            </label>
            <span className="small muted">{desktop ? m.drivePersonalHelpDesktop : m.drivePersonalHelp}</span>
            {!desktop && <code className="mono code-inline">{p.drive_redirect_uri}</code>}
          </div>
        )}
        <div className="row-actions start span-all">
          <button className="btn btn-primary" type="submit" disabled={save.isPending}>
            {m.oauthSave}
          </button>
        </div>
      </form>
    </section>
  );
}

type MailSettings = {
  enabled: boolean;
  host: string;
  port: number;
  security: string;
  username: string;
  has_password: boolean;
  from_email: string;
  from_name: string;
  active: "organisation" | "installation" | null;
  installation: boolean;
};

/** Courriels automatiques (ADR-0075) : serveur SMTP de l'organisation, essai immédiat. */
function MailCard() {
  const notice = useNotice();
  const qc = useQueryClient();
  const a = m.mail;
  const cur = useQuery({ queryKey: ["mail"], queryFn: () => api<MailSettings>("/admin/mail") });
  const save = useMutation({
    mutationFn: (body: object) => put("/admin/mail", body),
    onSuccess: () => {
      notice.ok(a.saved);
      void qc.invalidateQueries({ queryKey: ["mail"] });
    },
    onError: notice.error,
  });
  const trial = useMutation({
    mutationFn: (to: string) => post<{ sent_to: string }>("/admin/mail/test", to ? { to } : {}),
    onSuccess: (r) => notice.ok(a.testSent(r.sent_to)),
    onError: notice.error,
  });
  const [security, setSecurity] = useState<string | null>(null);
  const d = cur.data;
  if (!d) return null;
  const sec = security ?? d.security;
  const viaApi = sec === "brevo_api";
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    const password = String(f.get("password") ?? "");
    save.mutate({
      enabled: f.get("enabled") === "on",
      host: String(f.get("host") ?? ""),
      port: Number(f.get("port") || 587),
      security: String(f.get("security") ?? "starttls"),
      username: String(f.get("username") ?? ""),
      ...(password ? { password } : {}),
      from_email: String(f.get("from_email") ?? ""),
      from_name: String(f.get("from_name") ?? ""),
    });
  }
  return (
    <section id="reglage-courriels" className="card card-pad stack" aria-label={a.title}>
      {notice.view}
      <div className="page-head">
        <h2>{a.title}</h2>
        <span className={`badge ${d.active ? "badge-ok" : ""}`}>{d.active ? a.on : a.off}</span>
      </div>
      <p className="small muted">{a.intro}</p>
      {d.active === "installation" && <p className="small">{a.viaInstallation}</p>}
      <form className="form-grid" onSubmit={submit} key={`${d.host}-${d.enabled}-${d.from_email}-${d.username}`}>
        <label className="field">
          <span>{a.mode}</span>
          <select className="input" name="security" defaultValue={d.security} onChange={(e) => setSecurity(e.target.value)}>
            {Object.entries(a.securities).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </select>
        </label>
        {viaApi ? (
          <>
            <label className="field">
              <span>{a.apiKey}</span>
              <input
                className="input"
                name="password"
                type="password"
                autoComplete="off"
                maxLength={1024}
                placeholder={d.has_password && d.security === "brevo_api" ? a.passwordKept : "xkeysib-…"}
              />
            </label>
            <p className="small muted span-all">{a.apiHint}</p>
          </>
        ) : (
          <>
            <label className="field">
              <span>{a.host}</span>
              <input className="input" name="host" defaultValue={d.host} placeholder="smtp.exemple.org" autoComplete="off" maxLength={255} />
            </label>
            <label className="field">
              <span>{a.port}</span>
              <input className="input" name="port" type="number" min={1} max={65535} defaultValue={d.security === "brevo_api" ? 587 : d.port} />
            </label>
            <label className="field">
              <span>{a.username}</span>
              <input className="input" name="username" defaultValue={d.username} autoComplete="off" maxLength={255} disabled={sec === "none"} />
            </label>
            <label className="field">
              <span>{a.password}</span>
              <input
                className="input"
                name="password"
                type="password"
                autoComplete="new-password"
                maxLength={1024}
                disabled={sec === "none"}
                placeholder={d.has_password ? a.passwordKept : ""}
              />
            </label>
          </>
        )}
        <label className="field">
          <span>{a.fromEmail}</span>
          <input className="input" name="from_email" type="email" defaultValue={d.from_email} placeholder="ragoria@exemple.org" />
        </label>
        <label className="field">
          <span>{a.fromName}</span>
          <input className="input" name="from_name" defaultValue={d.from_name} maxLength={80} />
        </label>
        {!viaApi && <p className="small muted span-all">{a.hint}</p>}
        <label className="check span-all">
          <input type="checkbox" name="enabled" defaultChecked={d.enabled} /> {a.enable} <Why {...m.why.mail} />
        </label>
        <div className="row-actions start span-all">
          <button className="btn btn-primary" type="submit" disabled={save.isPending}>
            {a.save}
          </button>
        </div>
      </form>
      {d.active && (
        <form
          className="row-actions start mail-trial"
          onSubmit={(e) => {
            e.preventDefault();
            trial.mutate(String(new FormData(e.currentTarget).get("to") ?? "").trim());
          }}
        >
          <label className="field grow">
            <span>{a.testTo}</span>
            <input className="input" name="to" type="email" autoComplete="email" />
          </label>
          <button className="btn" type="submit" disabled={trial.isPending}>
            {a.test}
          </button>
        </form>
      )}
    </section>
  );
}

type ConnectApp = { kind: string; configured: boolean; origin: string | null; client_id: string | null; redirect_uri: string };

/** Applications des connecteurs (ADR-0071) : déclarées une fois, elles ouvrent la connexion par lien. */
function ConnectorApps() {
  const list = useQuery({ queryKey: ["connect-apps"], queryFn: () => api<{ items: ConnectApp[] }>("/admin/connect/apps") });
  const a = t.connectors.apps;
  // Le service renvoie vers l'adresse de retour : si ce n'est pas l'adresse utilisée ici (relais, nom
  // de l'hébergeur…), le cookie de départ n'y est pas et la connexion échoue. On le dit avant.
  const here = window.location.origin;
  const back = list.data?.items[0]?.redirect_uri;
  const elsewhere = back && !back.startsWith(`${here}/`) ? new URL(back).origin : null;
  return (
    <section id="reglage-connecteurs-lien" className="card card-pad stack connect-apps" aria-label={a.title}>
      <div>
        <h2>{a.title}</h2>
        <p className="small muted">{a.intro}</p>
      </div>
      {elsewhere && (
        <p className="alert alert-warn small" role="alert">
          {a.otherOrigin(elsewhere, here)}
        </p>
      )}
      {list.data?.items.map((app) => <ConnectorAppRow key={app.kind} app={app} />)}
    </section>
  );
}

function ConnectorAppRow({ app }: { app: ConnectApp }) {
  const notice = useNotice();
  const qc = useQueryClient();
  const a = t.connectors.apps;
  const name = t.connectors.catalog[app.kind]?.name ?? app.kind;
  const done = (text: string) => {
    notice.ok(text);
    void qc.invalidateQueries({ queryKey: ["connect-apps"] });
    void qc.invalidateQueries({ queryKey: ["sources-connect"] });
  };
  const save = useMutation({
    mutationFn: (body: object) => put(`/admin/connect/apps/${app.kind}`, body),
    onSuccess: () => done(a.saved(name)),
    onError: notice.error,
  });
  const remove = useMutation({
    mutationFn: () => del(`/admin/connect/apps/${app.kind}`),
    onSuccess: () => done(a.removed(name)),
    onError: notice.error,
  });
  const mine = Boolean(app.client_id);
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    const secret = String(f.get("client_secret") ?? "").trim();
    save.mutate({ client_id: String(f.get("client_id") ?? "").trim(), ...(secret ? { client_secret: secret } : {}) });
    e.currentTarget.reset();
  }
  return (
    <div className="connect-app stack" role="group" aria-label={name}>
      <div className="connect-app-head">
        <ConnectorLogo kind={app.kind} size="sm" />
        <h3>{name}</h3>
        <span className={`badge ${app.configured ? "badge-ok" : ""}`}>{app.configured ? a.configured : a.missing}</span>
      </div>
      <p className="small muted">
        {a.help[app.kind]}
        {app.origin && !mine && <> · {a.origin[app.origin]}</>}
      </p>
      {notice.view}
      <div className="field">
        <span>{a.redirect}</span>
        <code className="mono code-inline">{app.redirect_uri}</code>
      </div>
      <form className="form-grid" onSubmit={submit} key={app.client_id ?? ""}>
        <label className="field">
          <span>{a.clientId(name)}</span>
          <input className="input" name="client_id" required defaultValue={app.client_id ?? ""} maxLength={300} autoComplete="off" />
        </label>
        <label className="field">
          <span>{a.secret}</span>
          <input
            className="input"
            name="client_secret"
            type="password"
            autoComplete="new-password"
            maxLength={1024}
            required={!mine}
            placeholder={mine ? a.secretKept : ""}
          />
        </label>
        <div className="row-actions start span-all">
          <button className="btn btn-primary" type="submit" disabled={save.isPending}>
            {a.save}
          </button>
          {mine && (
            <button className="btn btn-ghost btn-danger" type="button" disabled={remove.isPending} onClick={() => remove.mutate()}>
              {a.remove}
            </button>
          )}
        </div>
      </form>
    </div>
  );
}

type LicenseInfo = {
  status: "active" | "expired" | "unlicensed";
  license_id: string | null;
  license_type: string | null;
  organization: string | null;
  expires_at: string | null;
  max_users: number | null;
  max_sources: number | null;
  features: string[];
  usage: { users: number; sources: number };
  history: { license_id: string; license_type: string; activated_at: string; expires_at: string | null; status: string }[];
  verifiable: boolean;
};

function License() {
  const notice = useNotice();
  const qc = useQueryClient();
  const info = useQuery({ queryKey: ["license"], queryFn: () => api<LicenseInfo>("/admin/license") });
  const activate = useMutation({
    mutationFn: (document: string) => post("/admin/license", { document }),
    onSuccess: () => {
      notice.ok(m.licenseActivated);
      void qc.invalidateQueries({ queryKey: ["license"] });
    },
    onError: notice.error,
  });
  const d = info.data;
  if (!d) return null;
  const limit = (used: number, max: number | null) => (max ? `${used} / ${max}` : `${used} (${m.licenseNoLimit})`);
  return (
    <>
      {notice.view}
      <section id="reglage-licence" className="card card-pad stack">
        <div className="page-head">
          <h2>{m.licenseTitle}</h2>
          <span className={`badge ${d.status === "active" ? "badge-ok" : "badge-warn"}`}>{m.licenseStatus[d.status]}</span>
        </div>
        {d.status === "unlicensed" && <p className="small muted">{m.licenseUnlicensed}</p>}
        {d.status === "expired" && <p className="alert alert-warn small">{m.licenseExpired(formatDate(d.expires_at))}</p>}
        {d.license_id && (
          <dl className="detail-grid">
            <dt>{m.licenseId}</dt>
            <dd className="mono">{d.license_id}</dd>
            <dt>{m.licenseType}</dt>
            <dd>{m.licenseTypes[d.license_type ?? ""] ?? d.license_type}</dd>
            <dt>{m.licenseOrg}</dt>
            <dd>{d.organization}</dd>
            <dt>{m.licenseExpires}</dt>
            <dd>{d.expires_at ? formatDate(d.expires_at) : m.licenseNever}</dd>
            <dt>{m.licenseFeatures}</dt>
            <dd>{d.features.length ? d.features.join(", ") : "—"}</dd>
          </dl>
        )}
        <dl className="detail-grid">
          <dt>{m.licenseUsers}</dt>
          <dd>{limit(d.usage.users, d.max_users)}</dd>
          <dt>{m.licenseSources}</dt>
          <dd>{limit(d.usage.sources, d.max_sources)}</dd>
        </dl>
      </section>
      <LicenseShop maxUsers={d.max_users} />
      <section id="reglage-activer-licence" className="card card-pad stack">
        <h2>{m.licenseImport}</h2>
        <p className="small muted">{d.verifiable ? m.licenseImportHelp : m.licenseNoKey}</p>
        <label className="field">
          <span>{m.licenseFile}</span>
          <input
            className="input"
            type="file"
            accept=".json,.lic,application/json"
            disabled={!d.verifiable || activate.isPending}
            onChange={(e) => {
              const file = e.target.files?.[0];
              if (file) void file.text().then((text) => activate.mutate(text));
              e.target.value = "";
            }}
          />
        </label>
      </section>
      {d.history.length > 0 && (
        <div className="card table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th>{m.licenseId}</th>
                <th>{m.licenseType}</th>
                <th>{m.licenseActivatedAt}</th>
                <th>{m.licenseExpires}</th>
                <th>{m.status}</th>
              </tr>
            </thead>
            <tbody>
              {d.history.map((h) => (
                <tr key={h.license_id}>
                  <td className="mono small">{h.license_id}</td>
                  <td>{m.licenseTypes[h.license_type] ?? h.license_type}</td>
                  <td>{formatDate(h.activated_at)}</td>
                  <td>{h.expires_at ? formatDate(h.expires_at) : m.licenseNever}</td>
                  <td>{m.licenseRowStatus[h.status] ?? h.status}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}

type Backup = {
  id: string;
  kind: string;
  status: string;
  name: string | null;
  size_bytes: number | null;
  started_at: string;
  finished_at: string | null;
  error: string | null;
};

function Backups() {
  const notice = useNotice();
  const qc = useQueryClient();
  const backups = useQuery({
    queryKey: ["backups"],
    queryFn: () => api<{ items: Backup[] }>("/admin/backups"),
    refetchInterval: 10000,
  });
  const request = useMutation({
    mutationFn: () => post("/admin/backup"),
    onSuccess: () => {
      notice.ok(isDesktop() ? m.backupRequestedPc : m.backupRequested);
      void qc.invalidateQueries({ queryKey: ["backups"] });
    },
    onError: notice.error,
  });
  const busy = backups.data?.items.some((b) => b.status === "requested" || b.status === "running");
  return (
    <>
      <div className="page-head">
        <p className="muted small">{isDesktop() ? m.backupsIntroPc : m.backupsIntro}</p>
        <div className="row-actions">
          {isDesktop() && (
            <button className="btn" type="button" onClick={() => void pc.openDataDir()}>
              {m.backupFolder}
            </button>
          )}
          <button className="btn btn-primary" type="button" disabled={busy || request.isPending} onClick={() => request.mutate()}>
            {m.backupNow}
          </button>
        </div>
      </div>
      {notice.view}
      <div id="reglage-sauvegardes" className="card table-wrap">
        <table className="table">
          <thead>
            <tr>
              <th>{m.backupDate}</th>
              <th>{m.backupKind}</th>
              <th>{m.status}</th>
              <th>{m.backupName}</th>
              <th className="num">{m.backupSize}</th>
              <th>{m.lastError}</th>
            </tr>
          </thead>
          <tbody>
            {backups.data?.items.length === 0 && (
              <tr>
                <td colSpan={6} className="muted">
                  {m.noBackup}
                </td>
              </tr>
            )}
            {backups.data?.items.map((b) => (
              <tr key={b.id}>
                <td>{formatDate(b.finished_at ?? b.started_at, true)}</td>
                <td>{m.backupKinds[b.kind] ?? b.kind}</td>
                <td>
                  <span className={`badge ${b.status === "verified" ? "badge-ok" : b.status === "failed" ? "badge-danger" : "badge-accent"}`}>
                    {m.backupStatus[b.status] ?? b.status}
                  </span>
                </td>
                <td className="mono small">{b.name ?? ""}</td>
                <td className="num">{b.size_bytes ? `${Math.round(b.size_bytes / 1048576)} Mo` : ""}</td>
                <td className="small text-danger">{b.error ?? ""}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

function RagSettings() {
  const notice = useNotice();
  const qc = useQueryClient();
  const current = useQuery({
    queryKey: ["rag-settings"],
    queryFn: () =>
      api<{
        log_question_text: boolean;
        context_passages: number;
        reconstruction: boolean;
        general_knowledge: boolean;
        installation: { context_passages: number; retrieval_candidates: number; rerank_candidates: number };
      }>("/admin/settings"),
  });
  const save = useMutation({
    mutationFn: (body: object) => put("/admin/settings", body),
    onSuccess: () => {
      notice.ok(m.recoverySaved);
      void qc.invalidateQueries({ queryKey: ["rag-settings"] });
    },
    onError: notice.error,
  });
  if (!current.data) return null;
  const i = current.data.installation;
  return (
    <form
      id="reglage-reponses" className="card card-pad form-grid"
      onSubmit={(e) => {
        e.preventDefault();
        const f = new FormData(e.currentTarget);
        save.mutate({
          log_question_text: Boolean(f.get("log")),
          context_passages: Number(f.get("passages")),
          reconstruction: Boolean(f.get("reconstruction")),
          general_knowledge: Boolean(f.get("general")),
        });
      }}
    >
      <h2 className="span-all">{m.ragTitle}</h2>
      {notice.view}
      <div className="field">
        <label htmlFor="rg-passages">{m.ragPassages}</label>
        <input className="input" id="rg-passages" name="passages" type="number" min={2} max={12} required defaultValue={current.data.context_passages} />
        <span className="small muted">{m.ragPassagesHelp}</span>
      </div>
      <label className="check span-all">
        <input type="checkbox" name="log" defaultChecked={current.data.log_question_text} />
        {m.ragLog}
        <Why {...m.why.log} />
      </label>
      <p className="small muted span-all">{m.ragLogHelp}</p>
      <label className="check span-all">
        <input type="checkbox" name="reconstruction" defaultChecked={current.data.reconstruction} />
        {m.ragReconstruction}
        <Why {...m.why.reconstruction} />
      </label>
      <p className="small muted span-all">{m.ragReconstructionHelp}</p>
      <label className="check span-all">
        <input type="checkbox" name="general" defaultChecked={current.data.general_knowledge} />
        {m.ragGeneral}
        <Why {...m.why.general} />
      </label>
      <p className="small muted span-all">{m.ragGeneralHelp}</p>
      <p className="small muted span-all">{m.ragInstallation(i.retrieval_candidates, i.rerank_candidates)}</p>
      <div>
        <button className="btn btn-primary" type="submit" disabled={save.isPending}>
          {m.save}
        </button>
      </div>
    </form>
  );
}

function RetentionSettings() {
  const notice = useNotice();
  const qc = useQueryClient();
  const current = useQuery({
    queryKey: ["retention"],
    queryFn: () => api<{ conversations_days: number; audit_days: number }>("/admin/settings/retention"),
  });
  const save = useMutation({
    mutationFn: (body: object) => put("/admin/settings/retention", body),
    onSuccess: () => {
      notice.ok(m.recoverySaved);
      void qc.invalidateQueries({ queryKey: ["retention"] });
    },
    onError: notice.error,
  });
  if (!current.data) return null;
  return (
    <form
      id="reglage-conservation" className="card card-pad form-grid"
      onSubmit={(e) => {
        e.preventDefault();
        const f = new FormData(e.currentTarget);
        save.mutate({ conversations_days: Number(f.get("conversations")), audit_days: Number(f.get("audit")) });
      }}
    >
      <h2 className="span-all">{m.retentionTitle}</h2>
      <p className="small muted span-all">{m.retentionIntro}</p>
      {notice.view}
      <div className="field">
        <label htmlFor="rt-conv">{m.retentionConversations}</label>
        <input className="input" id="rt-conv" name="conversations" type="number" min={30} max={3650} required defaultValue={current.data.conversations_days} />
      </div>
      <div className="field">
        <label htmlFor="rt-audit">{m.retentionAudit}</label>
        <input className="input" id="rt-audit" name="audit" type="number" min={30} max={3650} required defaultValue={current.data.audit_days} />
      </div>
      <div>
        <button className="btn btn-primary" type="submit" disabled={save.isPending}>
          {m.save}
        </button>
      </div>
    </form>
  );
}

type UploadSettingsData = { enabled: boolean; max_documents: number; max_size_mb: number; available: boolean };

/** « Mes documents » (ADR-0038) : fermé par défaut ; plafond par personne. */
function UploadSettings() {
  const notice = useNotice();
  const qc = useQueryClient();
  const current = useQuery({
    queryKey: ["upload-settings"],
    queryFn: () => api<UploadSettingsData>("/admin/settings/uploads"),
  });
  const save = useMutation({
    mutationFn: (body: object) => put("/admin/settings/uploads", body),
    onSuccess: () => {
      notice.ok(m.recoverySaved);
      void qc.invalidateQueries({ queryKey: ["upload-settings"] });
      void qc.invalidateQueries({ queryKey: ["my-documents"] });
    },
    onError: notice.error,
  });
  const d = current.data;
  if (!d) return null;
  return (
    <form
      id="reglage-depot" className="card card-pad form-grid"
      onSubmit={(e) => {
        e.preventDefault();
        const f = new FormData(e.currentTarget);
        save.mutate({
          enabled: f.get("enabled") === "on",
          max_documents: Number(f.get("max_documents")),
          max_size_mb: Number(f.get("max_size_mb")),
        });
      }}
    >
      <h2 className="span-all">{m.uploadsTitle}</h2>
      <p className="small muted span-all">{m.uploadsIntro}</p>
      {!d.available && <p className="small span-all">{m.uploadsUnavailable}</p>}
      {notice.view}
      <label className="check span-all">
        <input type="checkbox" name="enabled" defaultChecked={d.enabled} disabled={!d.available} /> {m.uploadsEnabled} <Why {...m.why.uploads} />
      </label>
      <div className="field">
        <label htmlFor="up-max">{m.uploadsMax}</label>
        <input className="input" id="up-max" name="max_documents" type="number" min={1} max={100} required defaultValue={d.max_documents} disabled={!d.available} />
      </div>
      <div className="field">
        <label htmlFor="up-size">{m.uploadsSize}</label>
        <input className="input" id="up-size" name="max_size_mb" type="number" min={1} max={50} required defaultValue={d.max_size_mb} disabled={!d.available} />
      </div>
      <div>
        <button className="btn btn-primary" type="submit" disabled={save.isPending || !d.available}>
          {m.save}
        </button>
      </div>
    </form>
  );
}

type Group = { id: string; name: string; members: string[]; managed_by?: "scim" | null };

function Groups() {
  const qc = useQueryClient();
  const notice = useNotice();
  const groups = useQuery({ queryKey: ["groups"], queryFn: () => api<{ items: Group[] }>("/groups") });
  const users = useQuery({ queryKey: ["users"], queryFn: () => api<{ items: User[] }>("/users") });
  const [editing, setEditing] = useState<string | null>(null);
  const [chosen, setChosen] = useState<Set<string>>(new Set());
  const refresh = () => {
    void qc.invalidateQueries({ queryKey: ["groups"] });
    void qc.invalidateQueries({ queryKey: ["spaces"] });
  };
  const create = useMutation({ mutationFn: (name: string) => post("/groups", { name }), onSuccess: refresh, onError: notice.error });
  const members = useMutation({
    mutationFn: (id: string) => put(`/groups/${id}/members`, [...chosen]),
    onSuccess: () => {
      setEditing(null);
      notice.ok(m.membersSaved);
      refresh();
    },
    onError: notice.error,
  });
  const rename = useMutation({
    mutationFn: ({ id, name }: { id: string; name: string }) => put(`/groups/${id}`, { name }),
    onSuccess: refresh,
    onError: notice.error,
  });
  const remove = useMutation({ mutationFn: (id: string) => del(`/groups/${id}`), onSuccess: refresh, onError: notice.error });
  const nameOf = (id: string) => users.data?.items.find((u) => u.id === id)?.display_name ?? "?";

  return (
    <>
      <p id="reglage-groupes" className="muted small reglage-anchor">{m.groupsIntro}</p>
      {notice.view}
      {groups.data?.items.length === 0 && <p className="small muted">{m.noGroup}</p>}
      {groups.data?.items.map((g) => (
        <section key={g.id} className="card card-pad stack">
          <div className="page-head">
            <h2>
              {g.name}
              {g.managed_by === "scim" && (
                <span className="badge badge-accent title-badge" title={t.enterprise.badgeScimHint}>
                  {t.enterprise.badgeScim}
                </span>
              )}
            </h2>
            <div className="row-actions">
              <button
                className="btn btn-ghost small"
                type="button"
                onClick={() => {
                  const name = window.prompt(m.renameGroup, g.name);
                  if (name && name.trim() && name.trim() !== g.name) rename.mutate({ id: g.id, name: name.trim() });
                }}
              >
                {m.renameGroup}
              </button>
              <button
                className="btn btn-ghost small"
                type="button"
                onClick={() => window.confirm(m.confirmDeleteGroup(g.name)) && remove.mutate(g.id)}
              >
                {m.deleteGroup}
              </button>
            </div>
          </div>
          {editing === g.id ? (
            <>
              <div className="checks">
                {users.data?.items.map((u) => (
                  <label key={u.id} className="check">
                    <input
                      type="checkbox"
                      checked={chosen.has(u.id)}
                      onChange={(e) => {
                        const next = new Set(chosen);
                        if (e.target.checked) next.add(u.id);
                        else next.delete(u.id);
                        setChosen(next);
                      }}
                    />
                    {u.display_name}
                  </label>
                ))}
              </div>
              <div className="row-actions start">
                <button className="btn btn-primary small" type="button" onClick={() => members.mutate(g.id)}>
                  {m.save}
                </button>
                <button className="btn btn-ghost small" type="button" onClick={() => setEditing(null)}>
                  {m.cancel}
                </button>
              </div>
            </>
          ) : (
            <div className="detail-badges">
              {g.members.length === 0 && <span className="small muted">{m.noMember}</span>}
              {g.members.map((id) => (
                <span key={id} className="badge">
                  {nameOf(id)}
                </span>
              ))}
              <button
                className="btn btn-ghost small"
                type="button"
                onClick={() => {
                  setChosen(new Set(g.members));
                  setEditing(g.id);
                }}
              >
                {m.editMembers}
              </button>
            </div>
          )}
        </section>
      ))}
      <form
        className="inline-form"
        onSubmit={(e) => {
          e.preventDefault();
          const input = e.currentTarget.elements.namedItem("group") as HTMLInputElement;
          if (input.value.trim()) create.mutate(input.value.trim());
          input.value = "";
        }}
      >
        <input className="input" name="group" placeholder={m.newGroup} aria-label={m.newGroup} maxLength={120} />
        <button className="btn btn-primary" type="submit">
          {m.create}
        </button>
      </form>
    </>
  );
}

function Spaces() {
  const qc = useQueryClient();
  const notice = useNotice();
  const spaces = useQuery({ queryKey: ["spaces"], queryFn: () => api<{ items: Space[] }>("/spaces") });
  const users = useQuery({ queryKey: ["users"], queryFn: () => api<{ items: User[] }>("/users") });
  const groups = useQuery({ queryKey: ["groups"], queryFn: () => api<{ items: Group[] }>("/groups") });
  const [editing, setEditing] = useState<string | null>(null);
  const [chosen, setChosen] = useState<Set<string>>(new Set()); // « user:<id> » ou « group:<id> »
  const toggle = (key: string, on: boolean) => {
    const next = new Set(chosen);
    if (on) next.add(key);
    else next.delete(key);
    setChosen(next);
  };
  const save = useMutation({
    mutationFn: (id: string) =>
      put(
        `/spaces/${id}/grants`,
        [...chosen].map((k) => {
          const [principal_type, principal_id] = k.split(":");
          return { principal_type, principal_id };
        }),
      ),
    onSuccess: () => {
      setEditing(null);
      notice.ok(m.grantsSaved);
      void qc.invalidateQueries({ queryKey: ["spaces"] });
    },
    onError: notice.error,
  });
  const create = useMutation({
    mutationFn: (body: { name: string; kind: string }) => post("/spaces", body),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["spaces"] });
      void qc.invalidateQueries({ queryKey: ["my-spaces"] });
    },
    onError: notice.error,
  });
  // Nom, type et description (ADR-0060) : modifiés en place, sans toucher aux autorisations.
  const [details, setDetails] = useState<{ id: string; name: string; kind: string; description: string } | null>(null);
  const saveDetails = useMutation({
    mutationFn: (d: NonNullable<typeof details>) =>
      put(`/spaces/${d.id}`, { name: d.name.trim(), kind: d.kind, description: d.description.trim() || null }),
    onSuccess: () => {
      setDetails(null);
      notice.ok(m.spaceSaved);
      void qc.invalidateQueries({ queryKey: ["spaces"] });
      void qc.invalidateQueries({ queryKey: ["my-spaces"] });
      void qc.invalidateQueries({ queryKey: ["agents"] });
    },
    onError: notice.error,
  });
  // Les espaces « Mes documents » de chacun ne s'administrent pas ici.
  const shared = (spaces.data?.items ?? []).filter((s) => s.kind !== "personnel");

  return (
    <>
      <p id="reglage-espaces" className="muted small reglage-anchor">{m.spacesIntro}</p>
      {notice.view}
      {shared.map((s) => {
        const KindIcon = SPACE_ICONS[s.kind] ?? IconFolder;
        return (
        <section key={s.id} className="card card-pad stack">
          <div className="page-head">
            <div className="space-title">
              <span className="agent-space-icon">
                <KindIcon />
              </span>
              <div>
                <h2>{s.name}</h2>
                <span className="small muted">
                  {t.agents.spaceKinds[s.kind] ?? s.kind}
                  {s.description ? ` · ${s.description}` : ""}
                </span>
              </div>
            </div>
            <span className="row-actions">
              <span className="small muted">{m.sourcesCount(s.sources)}</span>
              {details?.id !== s.id && (
              <button
                className="btn btn-ghost small"
                type="button"
                onClick={() => setDetails({ id: s.id, name: s.name, kind: s.kind, description: s.description ?? "" })}
                aria-label={`${m.editSpace} : ${s.name}`}
              >
                {m.editSpace}
              </button>
              )}
            </span>
          </div>
          {details?.id === s.id && (
          <form
            className="stack space-details"
            onSubmit={(e) => {
              e.preventDefault();
              if (details.name.trim()) saveDetails.mutate(details);
            }}
          >
            <div className="space-details-row">
              <label className="field">
                <span>{m.spaceName}</span>
                <input className="input" value={details.name} maxLength={200} required onChange={(e) => setDetails({ ...details, name: e.target.value })} autoFocus />
              </label>
              <label className="field">
                <span>{m.spaceKind}</span>
                <select className="input" value={details.kind} onChange={(e) => setDetails({ ...details, kind: e.target.value })}>
                  {SPACE_KINDS.map((k) => (
                    <option key={k} value={k}>
                      {t.agents.spaceKinds[k]}
                    </option>
                  ))}
                </select>
              </label>
            </div>
            <label className="field">
              <span>{m.spaceDescription}</span>
              <input
                className="input"
                value={details.description}
                maxLength={500}
                placeholder={m.spaceDescriptionHint}
                onChange={(e) => setDetails({ ...details, description: e.target.value })}
              />
            </label>
            <div className="row-actions start">
              <button className="btn btn-primary small" type="submit" disabled={saveDetails.isPending}>
                {m.save}
              </button>
              <button className="btn btn-ghost small" type="button" onClick={() => setDetails(null)}>
                {m.cancel}
              </button>
            </div>
          </form>
          )}
          {editing === s.id ? (
            <>
              {(groups.data?.items.length ?? 0) > 0 && (
                <div className="checks">
                  {groups.data?.items.map((g) => (
                    <label key={g.id} className="check">
                      <input type="checkbox" checked={chosen.has(`group:${g.id}`)} onChange={(e) => toggle(`group:${g.id}`, e.target.checked)} />
                      {m.groupLabel(g.name)}
                    </label>
                  ))}
                </div>
              )}
              <div className="checks">
                {users.data?.items.map((u) => (
                  <label key={u.id} className="check">
                    <input type="checkbox" checked={chosen.has(`user:${u.id}`)} onChange={(e) => toggle(`user:${u.id}`, e.target.checked)} />
                    {u.display_name}
                  </label>
                ))}
              </div>
              <div className="row-actions start">
                <button className="btn btn-primary small" type="button" onClick={() => save.mutate(s.id)}>
                  {m.save}
                </button>
                <button className="btn btn-ghost small" type="button" onClick={() => setEditing(null)}>
                  {m.cancel}
                </button>
              </div>
            </>
          ) : (
            <div className="detail-badges">
              {s.grants.length === 0 && <span className="small muted">{m.noGrant}</span>}
              {s.grants.map((g) => (
                <span key={g.principal_id} className="badge badge-accent">
                  {g.principal_type === "group" ? m.groupLabel(g.name) : g.name}
                </span>
              ))}
              <button
                className="btn btn-ghost small"
                type="button"
                onClick={() => {
                  setChosen(new Set(s.grants.map((g) => `${g.principal_type}:${g.principal_id}`)));
                  setEditing(s.id);
                }}
              >
                {m.editGrants}
              </button>
            </div>
          )}
        </section>
        );
      })}
      <form
        className="inline-form"
        onSubmit={(e) => {
          e.preventDefault();
          const input = e.currentTarget.elements.namedItem("space") as HTMLInputElement;
          const kind = (e.currentTarget.elements.namedItem("kind") as HTMLSelectElement).value;
          if (input.value.trim()) create.mutate({ name: input.value.trim(), kind });
          input.value = "";
        }}
      >
        <input className="input" name="space" placeholder={m.newSpace} aria-label={m.newSpace} />
        <select className="input space-kind-select" name="kind" aria-label={m.spaceKind} defaultValue="general">
          {SPACE_KINDS.map((k) => (
            <option key={k} value={k}>
              {t.agents.spaceKinds[k]}
            </option>
          ))}
        </select>
        <button className="btn" type="submit">
          {m.create}
        </button>
      </form>
    </>
  );
}

function Identities() {
  const qc = useQueryClient();
  const notice = useNotice();
  const sources = useQuery({ queryKey: ["sources"], queryFn: () => api<{ items: { id: string; name: string; kind: string }[] }>("/sources") });
  const users = useQuery({ queryKey: ["users"], queryFn: () => api<{ items: User[] }>("/users") });
  const [source, setSource] = useState("");
  const current = source || sources.data?.items[0]?.id || "";
  const ids = useQuery({
    queryKey: ["identities", current],
    queryFn: () => api<{ items: Identity[]; to_confirm: number; unlinked_users: number }>(`/sources/${current}/identities`),
    enabled: !!current,
  });
  const refresh = () => qc.invalidateQueries({ queryKey: ["identities", current] });
  const act = useMutation({
    mutationFn: async (a: { kind: "confirm" | "unlink" | "link"; id: string; user?: string }) => {
      if (a.kind === "confirm") await post(`/principal-links/${a.id}/confirm`);
      else if (a.kind === "unlink") await del(`/principal-links/${a.id}`);
      else await put("/principal-links", { user_id: a.user, external_principal_id: a.id });
    },
    onSuccess: () => void refresh(),
    onError: notice.error,
  });
  const importCsv = useMutation({
    mutationFn: (csv: string) => post<{ imported: number }>(`/sources/${current}/principal-links/import`, { csv }),
    onSuccess: (r) => {
      notice.ok(m.imported(r.imported));
      void refresh();
    },
    onError: notice.error,
  });

  return (
    <>
      <p className="muted small">{m.identitiesIntro}</p>
      <div className="filters">
        <select className="input" aria-label={t.documents.source} value={current} onChange={(e) => setSource(e.target.value)}>
          {sources.data?.items.map((s) => (
            <option key={s.id} value={s.id}>
              {s.name} ({t.kinds[s.kind] ?? s.kind})
            </option>
          ))}
        </select>
      </div>
      {notice.view}
      {ids.data && (
        <div className="detail-badges">
          <span className={`badge ${ids.data.to_confirm ? "badge-warn" : "badge-ok"}`}>{m.toConfirm(ids.data.to_confirm)}</span>
          <span className="badge">{m.unlinked(ids.data.unlinked_users)}</span>
        </div>
      )}
      <div id="reglage-correspondances" className="card table-wrap">
        <table className="table">
          <thead>
            <tr>
              <th>{m.external}</th>
              <th>{m.kind}</th>
              <th>{m.localAccount}</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {ids.data?.items.length === 0 && (
              <tr>
                <td colSpan={4} className="muted">
                  {m.noIdentity}
                </td>
              </tr>
            )}
            {ids.data?.items.map((i) => (
              <tr key={i.id}>
                <td>
                  <strong>{i.display_name ?? i.external_id}</strong>
                  <div className="small muted">{[i.login, i.email].filter(Boolean).join(" · ")}</div>
                </td>
                <td>{i.kind === "user" ? m.user : m.group(i.memberships)}</td>
                <td>
                  {i.link ? (
                    <>
                      <span className="mono">{i.link.login}</span>{" "}
                      <span className={`badge ${i.link.verified ? "badge-ok" : "badge-warn"}`}>{i.link.verified ? m.confirmed : m.proposed}</span>
                    </>
                  ) : i.kind === "user" ? (
                    <select
                      className="input input-sm"
                      aria-label={m.linkTo}
                      value=""
                      onChange={(e) => e.target.value && act.mutate({ kind: "link", id: i.id, user: e.target.value })}
                    >
                      <option value="">{m.linkTo}</option>
                      {users.data?.items.map((u) => (
                        <option key={u.id} value={u.id}>
                          {u.display_name} ({u.login})
                        </option>
                      ))}
                    </select>
                  ) : (
                    <span className="small muted">{m.groupNote}</span>
                  )}
                </td>
                <td>
                  <div className="row-actions">
                  {i.link && !i.link.verified && (
                    <button className="btn btn-primary small" type="button" onClick={() => act.mutate({ kind: "confirm", id: i.id })}>
                      {m.confirm}
                    </button>
                  )}
                  {i.link && (
                    <button className="btn btn-ghost btn-danger small" type="button" onClick={() => act.mutate({ kind: "unlink", id: i.id })}>
                      {m.unlink}
                    </button>
                  )}
                </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <form
        id="reglage-import-csv" className="card card-pad stack"
        onSubmit={(e) => {
          e.preventDefault();
          const area = e.currentTarget.elements.namedItem("csv") as HTMLTextAreaElement;
          if (area.value.trim()) importCsv.mutate(area.value);
        }}
      >
        <h2>{m.importTitle}</h2>
        <p className="small muted">{m.importHelp}</p>
        <textarea className="input mono" name="csv" rows={4} placeholder={"login_local;identifiant_externe\nalice.mensah;42"} aria-label={m.importTitle} />
        <div>
          <button className="btn" type="submit" disabled={!current || importCsv.isPending}>
            {m.import}
          </button>
        </div>
      </form>
    </>
  );
}

function Jobs() {
  const qc = useQueryClient();
  const notice = useNotice();
  const jobs = useQuery({ queryKey: ["jobs"], queryFn: () => api<{ items: Job[] }>("/admin/jobs"), refetchInterval: 5000 });
  const act = useMutation({
    mutationFn: ({ id, what }: { id: number; what: "retry" | "cancel" }) => post(`/admin/jobs/${id}/${what}`),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["jobs"] }),
    onError: notice.error,
  });
  return (
    <>
    {notice.view}
    <HealthCard />
    <div id="reglage-activite" className="card table-wrap">
      <table className="table">
        <thead>
          <tr>
            <th>{m.job}</th>
            <th>{m.status}</th>
            <th className="num">{m.attempts}</th>
            <th>{m.created}</th>
            <th>{m.finished}</th>
            <th>{m.lastError}</th>
            <th />
          </tr>
        </thead>
        <tbody>
          {jobs.data?.items.map((j) => (
            <tr key={j.id}>
              <td>{m.jobKinds[j.kind] ?? j.kind}</td>
              <td>
                <span className={`badge ${j.status === "succeeded" ? "badge-ok" : j.status === "failed" ? "badge-danger" : "badge-accent"}`}>
                  {m.jobStatus[j.status] ?? j.status}
                </span>
              </td>
              <td className="num">{j.attempts}</td>
              <td>{formatDate(j.created_at, true)}</td>
              <td>{formatDate(j.finished_at, true)}</td>
              <td className="small text-danger">{j.last_error ?? ""}</td>
              <td>
                {(j.status === "failed" || j.status === "cancelled") && (
                  <button className="btn btn-ghost small" type="button" disabled={act.isPending} onClick={() => act.mutate({ id: j.id, what: "retry" })}>
                    {m.retryJob}
                  </button>
                )}
                {j.status === "queued" && (
                  <button className="btn btn-ghost small" type="button" disabled={act.isPending} onClick={() => act.mutate({ id: j.id, what: "cancel" })}>
                    {m.cancelJob}
                  </button>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
    </>
  );
}
