// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Boîte mail partagée et Nextcloud d'équipe (ADR-0092) : un compte, un espace, et tous ceux qui ont accès
// à cet espace en profitent. Le service ne dit pas qui a le droit de lire quoi : c'est l'espace qui décide.
import { useMutation } from "@tanstack/react-query";
import type { FormEvent } from "react";
import { post, put } from "../api";
import { t } from "../i18n";

const s = t.sources;

type SharedConfig = { address?: string; host?: string; folders?: string[]; days?: number; newsletters?: boolean; url?: string; login?: string; folder?: string };
export type SharedDetail = { name: string; config: object; credentials_configured?: boolean; space: { id: string; name: string } };

const text = (f: FormData, name: string) => String(f.get(name) ?? "").trim();
const lines = (v: string) => v.split("\n").map((x) => x.trim()).filter(Boolean);

/** Durées proposées, plus celle déjà enregistrée si elle n'en fait pas partie. */
export function dayChoices(current?: number): [string, string][] {
  const all = Object.entries(t.accounts.mail.dayOptions);
  return current && !t.accounts.mail.dayOptions[current] ? [...all, [String(current), t.accounts.mail.customDays(current)]] : all;
}

export function sharedConfig(kind: "imap" | "webdav", f: FormData): SharedConfig {
  if (kind === "webdav") return { url: text(f, "url"), login: text(f, "login"), folder: text(f, "folder") };
  return {
    address: text(f, "address").toLowerCase(),
    ...(text(f, "host") ? { host: text(f, "host") } : {}),
    folders: lines(text(f, "folders")),
    days: Number(f.get("days") || 365),
    newsletters: Boolean(f.get("newsletters")),
  };
}

export function SharedAccountForm({
  kind,
  sourceId,
  detail,
  start,
  spaces,
  onDone,
  onCancel,
}: {
  kind: "imap" | "webdav";
  sourceId: string | null;
  detail?: SharedDetail;
  start?: string;
  spaces: { id: string; name: string }[];
  onDone: (message: string) => void;
  onCancel: () => void;
}) {
  const mail = kind === "imap";
  const conf = (detail?.config ?? {}) as SharedConfig;
  const save = useMutation({
    mutationFn: async (f: FormData) => {
      const name = text(f, "name");
      const config = sharedConfig(kind, f);
      const password = String(f.get("password") ?? "").trim();
      if (sourceId) {
        if (password) await put(`/sources/${sourceId}/credentials`, { credentials: { password } });
        const r = await put<{ resync: boolean }>(`/sources/${sourceId}`, { name, config });
        return r.resync ? s.updatedResync : s.updated;
      }
      const created = await post<{ id: string }>("/sources", {
        kind,
        name,
        space_id: f.get("space"),
        config,
        credentials: { password },
        inherit_space_access: true,
      });
      await post(`/sources/${created.id}/sync`, { mode: "full" });
      return s.created;
    },
    onSuccess: onDone,
  });
  const title = detail ? s.formEdit(detail.name) : t.connectors.catalog[kind].add;
  const kept = detail?.credentials_configured ? s.keptPassword : mail ? s.mailPasswordHelp : s.cloudPasswordHelp;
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
      <p className="small muted span-all">{mail ? s.mailIntro : s.cloudIntro}</p>
      {save.isError && (
        <div className="alert alert-error span-all" role="alert">
          {save.error instanceof Error ? save.error.message : t.errors.generic}
        </div>
      )}
      <div className="field">
        <label htmlFor="sa-name">{s.name}</label>
        <input className="input" id="sa-name" name="name" required maxLength={200} defaultValue={detail?.name ?? t.connectors.catalog[kind].name} />
      </div>
      <div className="field">
        <label htmlFor="sa-space">{s.space}</label>
        <select className="input" id="sa-space" name="space" required disabled={!!detail} defaultValue={detail?.space.id}>
          {spaces.map((x) => (
            <option key={x.id} value={x.id}>
              {x.name}
            </option>
          ))}
        </select>
      </div>
      {mail ? (
        <div className="field">
          <label htmlFor="sa-address">{s.mailAddress}</label>
          <input className="input" id="sa-address" name="address" type="email" required maxLength={320} autoComplete="off" placeholder="contact@exemple.com" defaultValue={conf.address ?? start} />
        </div>
      ) : (
        <>
          <div className="field span-all">
            <label htmlFor="sa-url">{s.cloudUrl}</label>
            <input className="input" id="sa-url" name="url" required maxLength={500} spellCheck={false} placeholder="cloud.exemple.com" defaultValue={conf.url} />
            <span className="small muted">{s.cloudUrlHelp}</span>
          </div>
          <div className="field">
            <label htmlFor="sa-login">{s.cloudLogin}</label>
            <input className="input" id="sa-login" name="login" required maxLength={200} autoComplete="off" spellCheck={false} defaultValue={conf.login} />
          </div>
        </>
      )}
      <div className="field">
        <label htmlFor="sa-password">{mail ? s.mailPassword : s.cloudPassword}</label>
        <input className="input" id="sa-password" name="password" type="password" required={!detail} maxLength={1024} autoComplete="new-password" />
        <span className="small muted">{kept}</span>
      </div>
      {mail ? (
        <details className="span-all acc-more">
          <summary>{t.accounts.mail.options}</summary>
          <div className="acc-options">
            <div className="field">
              <label htmlFor="sa-days">{t.accounts.mail.days}</label>
              <select className="input" id="sa-days" name="days" defaultValue={String(conf.days ?? 365)}>
                {dayChoices(conf.days).map(([v, label]) => (
                  <option key={v} value={v}>
                    {label}
                  </option>
                ))}
              </select>
            </div>
            <div className="field">
              <label htmlFor="sa-host">{s.mailHost}</label>
              <input className="input" id="sa-host" name="host" maxLength={253} spellCheck={false} placeholder="imap.exemple.com" defaultValue={conf.host} />
              <span className="small muted">{s.mailHostHelp}</span>
            </div>
            <div className="field span-all">
              <label htmlFor="sa-folders">{s.mailFolders}</label>
              <textarea className="input" id="sa-folders" name="folders" rows={2} spellCheck={false} defaultValue={(conf.folders ?? []).join("\n")} />
              <span className="small muted">{s.mailFoldersHelp}</span>
            </div>
            <label className="check span-all">
              <input type="checkbox" name="newsletters" defaultChecked={conf.newsletters} /> {s.mailNewsletters}
            </label>
          </div>
        </details>
      ) : (
        <div className="field span-all">
          <label htmlFor="sa-folder">{s.cloudFolder}</label>
          <input className="input" id="sa-folder" name="folder" maxLength={500} spellCheck={false} placeholder="Équipe/Contrats" defaultValue={conf.folder} />
          <span className="small muted">{s.cloudFolderHelp}</span>
        </div>
      )}
      <div className="row-actions start span-all">
        <button className="btn btn-primary" type="submit" disabled={save.isPending}>
          {detail ? s.save : s.create}
        </button>
        <button className="btn btn-ghost" type="button" onClick={onCancel}>
          {s.cancel}
        </button>
      </div>
    </form>
  );
}
