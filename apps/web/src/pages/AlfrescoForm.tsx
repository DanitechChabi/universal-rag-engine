// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Modifier un Alfresco déjà relié (ADR-0113) : nom, dossier lu, compte et mot de passe. L'ajout passe par l'adresse.
import { useMutation } from "@tanstack/react-query";
import type { FormEvent } from "react";
import { put } from "../api";
import { t } from "../i18n";

const s = t.sources;
const a = t.connectors.address;

export type AlfrescoDetail = { name: string; config: { url?: string; front_url?: string; username?: string; folder?: string }; space: { name: string } };

export function AlfrescoForm({ sourceId, detail, onDone, onCancel }: { sourceId: string; detail: AlfrescoDetail; onDone: (m: string) => void; onCancel: () => void }) {
  const save = useMutation({
    mutationFn: async (f: FormData) => {
      const text = (n: string) => String(f.get(n) ?? "").trim();
      const password = String(f.get("password") ?? "");
      if (password) await put(`/sources/${sourceId}/credentials`, { credentials: { password } });
      const config = { ...detail.config, username: text("username"), folder: text("folder") };
      const r = await put<{ resync: boolean }>(`/sources/${sourceId}`, { name: text("name"), config });
      return r.resync ? s.updatedResync : s.updated;
    },
    onSuccess: onDone,
  });
  const title = s.formEdit(detail.name);
  return (
    <form
      className="card card-pad form-grid source-form is-account"
      aria-label={title}
      onSubmit={(e: FormEvent<HTMLFormElement>) => {
        e.preventDefault();
        save.mutate(new FormData(e.currentTarget));
      }}
    >
      <h2 className="span-all">{title}</h2>
      <p className="small muted span-all">{detail.config.url}</p>
      {save.error && (
        <div className="alert alert-error span-all" role="alert">
          {save.error.message || t.errors.generic}
        </div>
      )}
      <div className="field">
        <label htmlFor="al-name">{s.name}</label>
        <input className="input" id="al-name" name="name" required maxLength={200} defaultValue={detail.name} />
      </div>
      <div className="field">
        <label htmlFor="al-space">{s.space}</label>
        <input className="input" id="al-space" value={detail.space.name} disabled />
      </div>
      <div className="field">
        <label htmlFor="al-user">{a.username}</label>
        <input className="input" id="al-user" name="username" required maxLength={320} autoComplete="off" spellCheck={false} defaultValue={detail.config.username} />
      </div>
      <div className="field">
        <label htmlFor="al-password">{a.password}</label>
        <input className="input" id="al-password" name="password" type="password" maxLength={1024} autoComplete="new-password" />
        <span className="small muted">{s.keptPassword}</span>
      </div>
      <div className="field span-all">
        <label htmlFor="al-folder">{a.folderPath}</label>
        <input className="input" id="al-folder" name="folder" maxLength={500} spellCheck={false} placeholder="Sites/juridique/documentLibrary/Contrats" defaultValue={detail.config.folder} />
        <span className="small muted">{a.folderHelp}</span>
      </div>
      <p className="small muted span-all">{a.rights}</p>
      <div className="row-actions start span-all">
        <button className="btn btn-primary" type="submit" disabled={save.isPending}>
          {s.save}
        </button>
        <button className="btn btn-ghost" type="button" onClick={onCancel}>
          {s.cancel}
        </button>
      </div>
    </form>
  );
}
