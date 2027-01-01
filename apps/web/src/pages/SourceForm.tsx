// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
import { useMutation, useQuery } from "@tanstack/react-query";
import { useRef, type FormEvent } from "react";
import { API, api, post, put } from "../api";
import { leave } from "../visite";
import { desktop, isDesktop } from "../desktop";
import { t } from "../i18n";
import { AlfrescoForm } from "./AlfrescoForm";
import { SharedAccountForm } from "./SharedAccountForm";

const s = t.sources;

type Detail = {
  id: string;
  name: string;
  kind: string;
  credentials_configured?: boolean;
  config: {
    roots?: string[];
    mode?: string;
    delegated_user?: string;
    shared_drive_ids?: string[];
    public_links?: string;
    tenant_id?: string;
    client_id?: string;
    sites?: string[];
    drive_ids?: string[];
    onedrive_users?: string[];
    site_groups?: Record<string, string>;
    organization_links?: string;
    root_pages?: string[];
    channels?: string[];
    days?: number;
    address?: string;
    vault_guid?: string;
    tls?: boolean;
    auth?: string;
    username?: string;
    domain?: string;
    classes?: number[];
  };
  inherit_space_access: boolean;
  space: { id: string; name: string };
  handwriting?: { enabled: boolean; available: boolean; reason: string | null };
};

export type SourceKind = "local_files" | "google_drive" | "microsoft365" | "notion" | "slack" | "mfiles" | "imap" | "webdav" | "alfresco";

const toLines = (v: FormDataEntryValue | null) =>
  String(v ?? "")
    .split("\n")
    .map((x) => x.trim())
    .filter(Boolean);

/** « Nom du groupe = identifiant » par ligne → correspondances des groupes SharePoint (ADR-0066). */
function parseGroups(v: FormDataEntryValue | null): Record<string, string> {
  const out: Record<string, string> = {};
  for (const line of toLines(v)) {
    const i = line.lastIndexOf("=");
    const name = i > 0 ? line.slice(0, i).trim() : "";
    const id = i > 0 ? line.slice(i + 1).trim() : "";
    if (!name || !id) throw new Error(s.m365GroupsInvalid(line));
    out[name] = id;
  }
  return out;
}

/**
 * Création ou modification d'une source « fichiers locaux », « Google Drive »
 * ou « Microsoft 365 » (§10.5, ADR-0032, ADR-0066).
 */
export function SourceForm({
  sourceId,
  kind: newKind = "local_files",
  allowedRoots,
  start,
  onDone,
  onCancel,
}: {
  sourceId: string | null;
  kind?: SourceKind;
  /** Adresse mail ou chemin déjà collé dans le champ d'adresse (ADR-0113) : pas à retaper. */
  start?: string;
  allowedRoots: string[];
  onDone: (message: string) => void;
  onCancel: () => void;
}) {
  const spaces = useQuery({
    queryKey: ["spaces"],
    queryFn: () => api<{ items: { id: string; name: string }[] }>("/spaces"),
  });
  const detail = useQuery({
    queryKey: ["source", sourceId],
    queryFn: () => api<Detail>(`/sources/${sourceId}`),
    enabled: sourceId !== null,
  });
  const rootsRef = useRef<HTMLTextAreaElement>(null);
  async function browse() {
    const folder = await desktop.pickFolder();
    const area = rootsRef.current;
    if (!folder || !area) return;
    const lines = area.value
      .split("\n")
      .map((l) => l.trim())
      .filter((l) => l && !allowedRoots.includes(l.replace(/[\\/]$/, "")));
    if (!lines.includes(folder)) lines.push(folder);
    area.value = lines.join("\n");
  }
  const kind = detail.data?.kind ?? newKind;
  const drive = kind === "google_drive";
  const m365 = kind === "microsoft365";
  const notion = kind === "notion";
  const slack = kind === "slack";
  const mfiles = kind === "mfiles";
  // Connexion en un clic (ADR-0085) : adresse de retour à autoriser par l'administrateur du coffre.
  const links = useQuery({
    queryKey: ["sources-connect"],
    queryFn: () =>
      api<{ items: { kind: string; available: boolean; redirect_uri?: string }[]; possible?: boolean }>(
        "/sources/connect",
      ),
    staleTime: 60_000,
    enabled: mfiles && sourceId === null,
  });
  const oneClick = links.data?.items.find((i) => i.kind === "mfiles" && i.available);
  const ocAddress = useRef<HTMLInputElement>(null);
  const ocVault = useRef<HTMLInputElement>(null);
  function connectMFiles() {
    const address = ocAddress.current?.value.trim() ?? "";
    if (!address) {
      ocAddress.current?.focus();
      return;
    }
    const q = new URLSearchParams({ address, vault: ocVault.current?.value.trim() ?? "" });
    leave(`${API}/sources/connect/mfiles?${q.toString()}`);
  }
  const save = useMutation({
    mutationFn: async (f: FormData) => {
      const message = mfiles
        ? await saveMFiles(f)
        : slack
        ? await saveSlack(f)
        : notion
        ? await saveNotion(f)
        : m365
        ? await saveM365(f)
        : drive
          ? await saveDrive(f)
          : await saveLocal(f);
      const before = detail.data?.handwriting?.enabled ?? false;
      const wanted = Boolean(f.get("handwriting"));
      if (sourceId && detail.data?.handwriting && wanted !== before) {
        await put(`/sources/${sourceId}/handwriting`, { enabled: wanted });
        return wanted ? s.handwritingOn : s.handwritingOff;
      }
      return message;
    },
    onSuccess: onDone,
  });

  async function saveLocal(f: FormData): Promise<string> {
    const roots = String(f.get("roots") ?? "")
      .split("\n")
      .map((x) => x.trim())
      .filter(Boolean);
    const inherit = Boolean(f.get("inherit"));
    const name = String(f.get("name") ?? "").trim();
    if (sourceId) {
      const r = await put<{ resync: boolean }>(`/sources/${sourceId}`, {
        name,
        config: { ...(detail.data?.config ?? {}), roots },
        inherit_space_access: inherit,
      });
      return r.resync ? s.updatedResync : s.updated;
    }
    const created = await post<{ id: string }>("/sources", {
      kind: "local_files",
      name,
      space_id: f.get("space"),
      config: { roots },
      inherit_space_access: inherit,
    });
    await post(`/sources/${created.id}/sync`, { mode: "full" });
    return s.created;
  }

  async function saveDrive(f: FormData): Promise<string> {
    const config = {
      mode: "workspace",
      delegated_user: String(f.get("delegated") ?? "").trim(),
      shared_drive_ids: String(f.get("drives") ?? "")
        .split(/[\s,;]+/)
        .map((x) => x.trim())
        .filter(Boolean),
      public_links: f.get("public") ? "space" : "ignore",
    };
    const keyFile = f.get("key") as File | null;
    let credentials: object | undefined;
    if (keyFile && keyFile.size > 0) {
      try {
        credentials = { service_account: JSON.parse(await keyFile.text()) };
      } catch {
        throw new Error(s.driveKeyInvalid);
      }
    }
    const name = String(f.get("name") ?? "").trim();
    const inherit = Boolean(f.get("inherit"));
    if (sourceId) {
      if (credentials)
        await put(`/sources/${sourceId}/credentials`, { credentials });
      const r = await put<{ resync: boolean }>(`/sources/${sourceId}`, {
        name,
        config,
        inherit_space_access: inherit,
      });
      return r.resync ? s.updatedResync : s.updated;
    }
    if (!credentials) throw new Error(s.driveKeyRequired);
    const created = await post<{ id: string }>("/sources", {
      kind: "google_drive",
      name,
      space_id: f.get("space"),
      config,
      credentials,
      inherit_space_access: inherit,
    });
    await post(`/sources/${created.id}/sync`, { mode: "full" });
    return s.created;
  }

  async function saveM365(f: FormData): Promise<string> {
    const config = {
      tenant_id: String(f.get("tenant") ?? "").trim(),
      client_id: String(f.get("client") ?? "").trim(),
      sites: toLines(f.get("sites")),
      drive_ids: toLines(f.get("driveIds")),
      onedrive_users: toLines(f.get("onedrive")),
      site_groups: parseGroups(f.get("groups")),
      organization_links: f.get("org") ? "space" : "ignore",
    };
    if (config.sites.length === 0 && config.onedrive_users.length === 0)
      throw new Error(s.m365ScopeRequired);
    const secret = String(f.get("secret") ?? "").trim();
    const credentials = secret ? { client_secret: secret } : undefined;
    const name = String(f.get("name") ?? "").trim();
    const inherit = Boolean(f.get("inherit"));
    if (sourceId) {
      if (credentials)
        await put(`/sources/${sourceId}/credentials`, { credentials });
      const r = await put<{ resync: boolean }>(`/sources/${sourceId}`, {
        name,
        config,
        inherit_space_access: inherit,
      });
      return r.resync ? s.updatedResync : s.updated;
    }
    if (!credentials) throw new Error(s.m365SecretRequired);
    const created = await post<{ id: string }>("/sources", {
      kind: "microsoft365",
      name,
      space_id: f.get("space"),
      config,
      credentials,
      inherit_space_access: inherit,
    });
    await post(`/sources/${created.id}/sync`, { mode: "full" });
    return s.created;
  }

  async function saveNotion(f: FormData): Promise<string> {
    const config = { root_pages: toLines(f.get("roots")) };
    if (config.root_pages.length === 0) throw new Error(s.notionRootsRequired);
    const token = String(f.get("token") ?? "").trim();
    const credentials = token ? { token } : undefined;
    const name = String(f.get("name") ?? "").trim();
    const inherit = Boolean(f.get("inherit"));
    if (sourceId) {
      if (credentials) await put(`/sources/${sourceId}/credentials`, { credentials });
      const r = await put<{ resync: boolean }>(`/sources/${sourceId}`, { name, config, inherit_space_access: inherit });
      return r.resync ? s.updatedResync : s.updated;
    }
    if (!credentials) throw new Error(s.notionTokenRequired);
    const created = await post<{ id: string }>("/sources", {
      kind: "notion",
      name,
      space_id: f.get("space"),
      config,
      credentials,
      inherit_space_access: inherit,
    });
    await post(`/sources/${created.id}/sync`, { mode: "full" });
    return s.created;
  }

  async function saveSlack(f: FormData): Promise<string> {
    const days = Number(f.get("days") || 365);
    const config = { channels: toLines(f.get("channels")).map((x) => x.replace(/^#/, "")), days };
    const token = String(f.get("token") ?? "").trim();
    const credentials = token ? { token } : undefined;
    const name = String(f.get("name") ?? "").trim();
    if (sourceId) {
      if (credentials) await put(`/sources/${sourceId}/credentials`, { credentials });
      const r = await put<{ resync: boolean }>(`/sources/${sourceId}`, { name, config });
      return r.resync ? s.updatedResync : s.updated;
    }
    if (!credentials) throw new Error(s.slackTokenRequired);
    const created = await post<{ id: string }>("/sources", {
      kind: "slack",
      name,
      space_id: f.get("space"),
      config,
      credentials,
      inherit_space_access: false, // droits par canal : « hériter de l'espace » n'ouvrirait rien de plus
    });
    await post(`/sources/${created.id}/sync`, { mode: "full" });
    return s.created;
  }

  async function saveMFiles(f: FormData): Promise<string> {
    const name = String(f.get("name") ?? "").trim();
    const classes = toLines(f.get("classes")).flatMap((x) => x.split(/[\s,;]+/)).filter(Boolean).map(Number);
    if (classes.some((n) => !Number.isInteger(n))) throw new Error(s.mfilesClassesInvalid);
    const oauth = detail.data?.config.auth === "oauth";
    const config = oauth
      ? { ...(detail.data?.config ?? {}), classes } // connexion d'entreprise : seuls le nom et les classes changent
      : {
          address: String(f.get("address") ?? "").trim(),
          vault_guid: String(f.get("vault") ?? "").trim(),
          tls: Boolean(f.get("tls")),
          auth: String(f.get("auth") ?? "mfiles"),
          username: String(f.get("username") ?? "").trim(),
          domain: String(f.get("domain") ?? "").trim(),
          classes,
          ...(String(f.get("ca") ?? "").trim() ? { ca_certificate: String(f.get("ca")).trim() } : {}),
        };
    const password = String(f.get("password") ?? "");
    const credentials = password ? { password } : undefined;
    if (sourceId) {
      if (credentials) await put(`/sources/${sourceId}/credentials`, { credentials });
      const r = await put<{ resync: boolean }>(`/sources/${sourceId}`, { name, config });
      return r.resync ? s.updatedResync : s.updated;
    }
    if (!credentials) throw new Error(s.mfilesPasswordRequired);
    const created = await post<{ id: string }>("/sources", {
      kind: "mfiles",
      name,
      space_id: f.get("space"),
      config,
      credentials,
      inherit_space_access: false, // droits donnés par M-Files pour chaque document
    });
    await post(`/sources/${created.id}/sync`, { mode: "full" });
    return s.created;
  }

  if (sourceId && !detail.data) return null;
  const d = detail.data;
  if (kind === "imap" || kind === "webdav") {
    if (!spaces.data) return null;
    return <SharedAccountForm kind={kind} sourceId={sourceId} detail={d} start={start} spaces={spaces.data.items} onDone={onDone} onCancel={onCancel} />;
  }
  if (kind === "alfresco" && sourceId && d) return <AlfrescoForm sourceId={sourceId} detail={d} onDone={onDone} onCancel={onCancel} />;

  const title = d
    ? s.formEdit(d.name)
    : mfiles
      ? s.formNewMFiles
      : slack
      ? s.formNewSlack
      : notion
      ? s.formNewNotion
      : m365
      ? s.formNewM365
      : drive
        ? s.formNewDrive
        : s.formNew;

  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    save.mutate(new FormData(e.currentTarget));
  }

  return (
    <form
      className="card card-pad form-grid source-form"
      onSubmit={submit}
      aria-label={title}
    >
      <h2 className="span-all">{title}</h2>
      {drive && <p className="small muted span-all">{s.driveIntro}</p>}
      {m365 && <p className="small muted span-all">{s.m365Intro}</p>}
      {notion && <p className="small muted span-all">{s.notionIntro}</p>}
      {mfiles && (
        <div className="span-all slack-intro">
          <p className="small muted">{s.mfilesIntro}</p>
          <p className="small span-all notion-rights" role="note">
            {s.mfilesNotValidated}
          </p>
        </div>
      )}
      {mfiles && !d && oneClick && (
        <fieldset className="span-all mfiles-oneclick">
          <legend>{s.mfilesOneClick}</legend>
          <p className="small muted">{s.mfilesOneClickHelp}</p>
          <div className="form-grid">
            <div className="field">
              <label htmlFor="oc-address">{s.mfilesAddress}</label>
              <input className="input mono" id="oc-address" ref={ocAddress} maxLength={300} spellCheck={false}
                placeholder="entreprise.cloudvault.m-files.com" />
            </div>
            <div className="field">
              <label htmlFor="oc-vault">{s.mfilesVaultOptional}</label>
              <input className="input mono" id="oc-vault" ref={ocVault} maxLength={40} spellCheck={false}
                placeholder="{xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx}" />
            </div>
          </div>
          <div className="row-actions start">
            <button className="btn btn-primary" type="button" onClick={connectMFiles}>
              {s.mfilesOneClickGo}
            </button>
          </div>
          {oneClick.redirect_uri && (
            <p className="small muted">
              {s.mfilesRedirect} <code className="mono">{oneClick.redirect_uri}</code>
            </p>
          )}
          <p className="small muted">{s.mfilesOrManual}</p>
        </fieldset>
      )}
      {slack && (
        <div className="span-all slack-intro">
          <p className="small muted">{s.slackIntro}</p>
          <ol className="small slack-steps">
            {s.slackSteps.map((step) => (
              <li key={step}>{step}</li>
            ))}
          </ol>
        </div>
      )}
      {save.error && (
        <div className="alert alert-error span-all" role="alert">
          {(save.error as Error).message}
        </div>
      )}
      <div className="field">
        <label htmlFor="sf-name">{s.name}</label>
        <input
          className="input"
          id="sf-name"
          name="name"
          required
          maxLength={200}
          defaultValue={d?.name ?? ""}
        />
      </div>
      <div className="field">
        <label htmlFor="sf-space">{s.space}</label>
        {d ? (
          <input
            className="input"
            id="sf-space"
            value={d.space.name}
            disabled
          />
        ) : spaces.data && spaces.data.items.length === 0 ? (
          <p className="small text-danger">{s.noSpace}</p>
        ) : (
          <select className="input" id="sf-space" name="space" required>
            {spaces.data?.items.map((sp) => (
              <option key={sp.id} value={sp.id}>
                {sp.name}
              </option>
            ))}
          </select>
        )}
      </div>
      {mfiles ? (
        d?.config.auth === "oauth" ? (
          <>
            <p className="small span-all notion-rights" role="note">
              {s.mfilesOauthSource(d.config.username ?? "")}
            </p>
            <div className="field span-all">
              <label htmlFor="sf-classes">{s.mfilesClasses}</label>
              <input className="input mono" id="sf-classes" name="classes" defaultValue={(d.config.classes ?? []).join(", ")} />
              <span className="small muted">{s.mfilesClassesHelp}</span>
            </div>
          </>
        ) : (
          <>
            <div className="field">
              <label htmlFor="sf-address">{s.mfilesAddress}</label>
              <input className="input mono" id="sf-address" name="address" required maxLength={300} spellCheck={false}
                defaultValue={d?.config.address ?? ""} placeholder="archives.entreprise.bj:7766" />
              <span className="small muted">{s.mfilesAddressHelp}</span>
            </div>
            <div className="field">
              <label htmlFor="sf-vault">{s.mfilesVault}</label>
              <input className="input mono" id="sf-vault" name="vault" required maxLength={40} spellCheck={false}
                defaultValue={d?.config.vault_guid ?? ""} placeholder="{xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx}" />
              <span className="small muted">{s.mfilesVaultHelp}</span>
            </div>
            <div className="field">
              <label htmlFor="sf-auth">{s.mfilesAuth}</label>
              <select className="input" id="sf-auth" name="auth" defaultValue={d?.config.auth ?? "mfiles"}>
                <option value="mfiles">{s.mfilesAuthMFiles}</option>
                <option value="windows">{s.mfilesAuthWindows}</option>
              </select>
            </div>
            <div className="field">
              <label htmlFor="sf-domain">{s.mfilesDomain}</label>
              <input className="input" id="sf-domain" name="domain" maxLength={200} defaultValue={d?.config.domain ?? ""} />
            </div>
            <div className="field">
              <label htmlFor="sf-username">{s.mfilesUser}</label>
              <input className="input" id="sf-username" name="username" required maxLength={200} autoComplete="off"
                defaultValue={d?.config.username ?? ""} />
              <span className="small muted">{s.mfilesUserHelp}</span>
            </div>
            <div className="field">
              <label htmlFor="sf-password">{s.mfilesPassword}</label>
              <input className="input" id="sf-password" name="password" type="password" required={!d} maxLength={1024}
                autoComplete="new-password" />
              <span className="small muted">{d?.credentials_configured ? s.mfilesPasswordKept : s.notionTokenHelp}</span>
            </div>
            <div className="field span-all">
              <label htmlFor="sf-classes">{s.mfilesClasses}</label>
              <input className="input mono" id="sf-classes" name="classes" defaultValue={(d?.config.classes ?? []).join(", ")} />
              <span className="small muted">{s.mfilesClassesHelp}</span>
            </div>
            <label className="check span-all">
              <input type="checkbox" name="tls" defaultChecked={d?.config.tls ?? true} />
              {s.mfilesTls}
            </label>
            <div className="field span-all">
              <label htmlFor="sf-ca">{s.mfilesCa}</label>
              <textarea className="input mono" id="sf-ca" name="ca" rows={2} spellCheck={false}
                placeholder="-----BEGIN CERTIFICATE-----" />
            </div>
          </>
        )
      ) : null}
      {mfiles && (
        <p className="small span-all notion-rights" role="note">
          {s.mfilesRights}
        </p>
      )}
      {mfiles ? null : slack ? (
        <>
          <div className="field span-all">
            <label htmlFor="sf-token">{s.slackToken}</label>
            <input
              className="input mono"
              id="sf-token"
              name="token"
              type="password"
              required={!d}
              maxLength={512}
              autoComplete="new-password"
              spellCheck={false}
              placeholder="xoxb-…"
            />
            <span className="small muted">{d?.credentials_configured ? s.notionTokenKept : s.notionTokenHelp}</span>
          </div>
          <div className="field">
            <label htmlFor="sf-channels">{s.slackChannels}</label>
            <textarea
              className="input mono"
              id="sf-channels"
              name="channels"
              rows={3}
              defaultValue={(d?.config.channels ?? []).map((x: string) => `#${x}`).join("\n")}
              placeholder="#general"
              spellCheck={false}
            />
            <span className="small muted">{s.slackChannelsHelp}</span>
          </div>
          <div className="field">
            <label htmlFor="sf-days">{s.slackDays}</label>
            <input
              className="input"
              id="sf-days"
              name="days"
              type="number"
              min={1}
              max={3650}
              defaultValue={d?.config.days ?? 365}
            />
          </div>
          <p className="small span-all notion-rights" role="note">
            {s.slackRights}
          </p>
          <p className="small muted span-all">{s.slackSlow}</p>
        </>
      ) : notion ? (
        <>
          <div className="field span-all">
            <label htmlFor="sf-token">{s.notionToken}</label>
            <input
              className="input mono"
              id="sf-token"
              name="token"
              type="password"
              required={!d}
              minLength={20}
              maxLength={512}
              autoComplete="new-password"
              spellCheck={false}
            />
            <span className="small muted">{d?.credentials_configured ? s.notionTokenKept : s.notionTokenHelp}</span>
          </div>
          <div className="field span-all">
            <label htmlFor="sf-roots">{s.notionRoots}</label>
            <textarea
              className="input mono"
              id="sf-roots"
              name="roots"
              rows={3}
              required
              defaultValue={(d?.config.root_pages ?? []).join("\n")}
              placeholder="https://www.notion.so/Wiki-interne-…"
              spellCheck={false}
            />
            <span className="small muted">{s.notionRootsHelp}</span>
          </div>
          <p className="small span-all notion-rights" role="note">
            {s.notionRights}
          </p>
        </>
      ) : m365 ? (
        <>
          <div className="field">
            <label htmlFor="sf-tenant">{s.m365Tenant}</label>
            <input
              className="input mono"
              id="sf-tenant"
              name="tenant"
              required
              maxLength={100}
              defaultValue={d?.config.tenant_id ?? ""}
              placeholder="contoso.onmicrosoft.com"
              autoComplete="off"
              spellCheck={false}
            />
            <span className="small muted">{s.m365TenantHelp}</span>
          </div>
          <div className="field">
            <label htmlFor="sf-client">{s.m365Client}</label>
            <input
              className="input mono"
              id="sf-client"
              name="client"
              required
              maxLength={100}
              defaultValue={d?.config.client_id ?? ""}
              placeholder="00000000-0000-0000-0000-000000000000"
              autoComplete="off"
              spellCheck={false}
            />
            <span className="small muted">{s.m365ClientHelp}</span>
          </div>
          <div className="field span-all">
            <label htmlFor="sf-secret">{s.m365Secret}</label>
            <input
              className="input mono"
              id="sf-secret"
              name="secret"
              type="password"
              required={!d}
              minLength={8}
              maxLength={1024}
              autoComplete="new-password"
              spellCheck={false}
            />
            <span className="small muted">
              {d?.credentials_configured ? s.m365SecretKept : s.m365SecretHelp}
            </span>
          </div>
          <div className="field span-all">
            <label htmlFor="sf-sites">{s.m365Sites}</label>
            <textarea
              className="input mono"
              id="sf-sites"
              name="sites"
              rows={2}
              defaultValue={(d?.config.sites ?? []).join("\n")}
              placeholder="contoso.sharepoint.com/sites/Juridique"
            />
            <span className="small muted">{s.m365SitesHelp}</span>
          </div>
          <div className="field span-all">
            <label htmlFor="sf-onedrive">{s.m365OneDrive}</label>
            <textarea
              className="input mono"
              id="sf-onedrive"
              name="onedrive"
              rows={2}
              defaultValue={(d?.config.onedrive_users ?? []).join("\n")}
              placeholder="alice@contoso.com"
            />
            <span className="small muted">{s.m365OneDriveHelp}</span>
          </div>
          <details className="span-all m365-more">
            <summary>{s.m365Advanced}</summary>
            <div className="field">
              <label htmlFor="sf-driveids">{s.m365DriveIds}</label>
              <textarea
                className="input mono"
                id="sf-driveids"
                name="driveIds"
                rows={2}
                defaultValue={(d?.config.drive_ids ?? []).join("\n")}
              />
              <span className="small muted">{s.m365DriveIdsHelp}</span>
            </div>
            <div className="field">
              <label htmlFor="sf-groups">{s.m365Groups}</label>
              <textarea
                className="input mono"
                id="sf-groups"
                name="groups"
                rows={3}
                defaultValue={Object.entries(d?.config.site_groups ?? {})
                  .map(([k, v]) => `${k} = ${v}`)
                  .join("\n")}
                placeholder="Membres de Juridique = 00000000-0000-0000-0000-000000000000"
              />
              <span className="small muted">{s.m365GroupsHelp}</span>
            </div>
          </details>
          <label className="check span-all">
            <input
              type="checkbox"
              name="org"
              defaultChecked={d?.config.organization_links === "space"}
            />
            {s.m365OrgLinks}
          </label>
        </>
      ) : drive ? (
        <>
          <div className="field">
            <label htmlFor="sf-delegated">{s.driveDelegated}</label>
            <input
              className="input"
              id="sf-delegated"
              name="delegated"
              type="email"
              required
              defaultValue={d?.config.delegated_user ?? ""}
              placeholder="admin@votre-domaine.com"
            />
            <span className="small muted">{s.driveDelegatedHelp}</span>
          </div>
          <div className="field">
            <label htmlFor="sf-key">{s.driveKey}</label>
            <input
              className="input"
              id="sf-key"
              name="key"
              type="file"
              accept=".json,application/json"
              required={!d}
            />
            <span className="small muted">
              {d?.credentials_configured ? s.driveKeyKept : s.driveKeyHelp}
            </span>
          </div>
          <div className="field span-all">
            <label htmlFor="sf-drives">{s.driveIds}</label>
            <textarea
              className="input mono"
              id="sf-drives"
              name="drives"
              rows={2}
              defaultValue={(d?.config.shared_drive_ids ?? []).join("\n")}
            />
            <span className="small muted">{s.driveIdsHelp}</span>
          </div>
          <label className="check span-all">
            <input
              type="checkbox"
              name="public"
              defaultChecked={d?.config.public_links === "space"}
            />
            {s.drivePublic}
          </label>
        </>
      ) : (
        <div className="field span-all">
          <label htmlFor="sf-roots">{s.roots}</label>
          <textarea
            className="input mono"
            id="sf-roots"
            ref={rootsRef}
            name="roots"
            rows={3}
            required
            defaultValue={
              (d?.config.roots ?? []).join("\n") ||
              start ||
              (allowedRoots[0] ? `${allowedRoots[0]}/` : "")
            }
          />
          {isDesktop() && (
            <div>
              <button className="btn small" type="button" onClick={browse}>
                {t.desktop.browse}
              </button>
            </div>
          )}
          <span className="small muted">
            {s.rootsHelp(allowedRoots.join(", "))}
          </span>
        </div>
      )}
      {!slack && !mfiles && (
        <>
          <label className="check span-all">
            <input
              type="checkbox"
              name="inherit"
              defaultChecked={d?.inherit_space_access ?? isDesktop()}
            />
            {s.inherit}
          </label>
          <p className="small muted span-all">{s.inheritHelp}</p>
        </>
      )}
      {d?.handwriting && (
        <div className="span-all handwriting">
          <label className="check">
            <input
              type="checkbox"
              name="handwriting"
              defaultChecked={d.handwriting.enabled}
              disabled={!d.handwriting.available && !d.handwriting.enabled}
            />
            {s.handwriting}
          </label>
          <p className="small muted">{s.handwritingHelp}</p>
          {!d.handwriting.available && d.handwriting.reason && (
            <p className="small handwriting-reason" role="note">
              {d.handwriting.reason}
            </p>
          )}
        </div>
      )}
      <div className="row-actions start span-all">
        <button
          className="btn btn-primary"
          type="submit"
          disabled={save.isPending}
        >
          {d ? s.save : s.create}
        </button>
        <button className="btn btn-ghost" type="button" onClick={onCancel}>
          {s.cancel}
        </button>
      </div>
    </form>
  );
}
