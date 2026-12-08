import { useMutation, useQuery } from "@tanstack/react-query";
import { useRef, type FormEvent } from "react";
import { api, post, put } from "../api";
import { desktop, isDesktop } from "../desktop";
import { t } from "../i18n";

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
  };
  inherit_space_access: boolean;
  space: { id: string; name: string };
  handwriting?: { enabled: boolean; available: boolean; reason: string | null };
};

/** Création ou modification d'une source « fichiers locaux » ou « Google Drive » (§10.5, ADR-0032). */
export function SourceForm({
  sourceId,
  kind: newKind = "local_files",
  allowedRoots,
  onDone,
  onCancel,
}: {
  sourceId: string | null;
  kind?: "local_files" | "google_drive";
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
  const save = useMutation({
    mutationFn: async (f: FormData) => {
      const message = drive ? await saveDrive(f) : await saveLocal(f);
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

  if (sourceId && !detail.data) return null;
  const d = detail.data;

  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    save.mutate(new FormData(e.currentTarget));
  }

  return (
    <form
      className="card card-pad form-grid"
      onSubmit={submit}
      aria-label={d ? s.formEdit(d.name) : drive ? s.formNewDrive : s.formNew}
    >
      <h2 className="span-all">
        {d ? s.formEdit(d.name) : drive ? s.formNewDrive : s.formNew}
      </h2>
      {drive && <p className="small muted span-all">{s.driveIntro}</p>}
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
      {drive ? (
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
      <label className="check span-all">
        <input
          type="checkbox"
          name="inherit"
          defaultChecked={d?.inherit_space_access ?? isDesktop()}
        />
        {s.inherit}
      </label>
      <p className="small muted span-all">{s.inheritHelp}</p>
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
