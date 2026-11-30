import { useMutation, useQuery } from "@tanstack/react-query";
import { type FormEvent } from "react";
import { api, post, put } from "../api";
import { t } from "../i18n";

const s = t.sources;

type Detail = {
  id: string;
  name: string;
  config: { roots?: string[] };
  inherit_space_access: boolean;
  space: { id: string; name: string };
};

/** Création ou modification d'une source « fichiers locaux » (§10.5). */
export function SourceForm({
  sourceId,
  allowedRoots,
  onDone,
  onCancel,
}: {
  sourceId: string | null;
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
  const save = useMutation({
    mutationFn: async (f: FormData) => {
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
    },
    onSuccess: onDone,
  });

  if (sourceId && !detail.data) return null;
  const d = detail.data;

  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    save.mutate(new FormData(e.currentTarget));
  }

  return (
    <form className="card card-pad form-grid" onSubmit={submit} aria-label={d ? s.formEdit(d.name) : s.formNew}>
      <h2 className="span-all">{d ? s.formEdit(d.name) : s.formNew}</h2>
      {save.error && (
        <div className="alert alert-error span-all" role="alert">
          {(save.error as Error).message}
        </div>
      )}
      <div className="field">
        <label htmlFor="sf-name">{s.name}</label>
        <input className="input" id="sf-name" name="name" required maxLength={200} defaultValue={d?.name ?? ""} />
      </div>
      <div className="field">
        <label htmlFor="sf-space">{s.space}</label>
        {d ? (
          <input className="input" id="sf-space" value={d.space.name} disabled />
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
      <div className="field span-all">
        <label htmlFor="sf-roots">{s.roots}</label>
        <textarea
          className="input mono"
          id="sf-roots"
          name="roots"
          rows={3}
          required
          defaultValue={(d?.config.roots ?? []).join("\n") || (allowedRoots[0] ? `${allowedRoots[0]}/` : "")}
        />
        <span className="small muted">{s.rootsHelp(allowedRoots.join(", "))}</span>
      </div>
      <label className="check span-all">
        <input type="checkbox" name="inherit" defaultChecked={d?.inherit_space_access ?? false} />
        {s.inherit}
      </label>
      <p className="small muted span-all">{s.inheritHelp}</p>
      <div className="row-actions start span-all">
        <button className="btn btn-primary" type="submit" disabled={save.isPending}>
          {d ? s.save : s.create}
        </button>
        <button className="btn btn-ghost" type="button" onClick={onCancel}>
          {s.cancel}
        </button>
      </div>
    </form>
  );
}
