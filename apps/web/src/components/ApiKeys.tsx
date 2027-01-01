// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useState, type FormEvent } from "react";
import { api, del, post } from "../api";
import { CopyField } from "./Enterprise";
import { formatDate } from "./ui";
import { t } from "../i18n";

/** Clés d'API (ADR-0084) : offre et quota du mois, portée vue avant de confier une clé, clé montrée une fois. */
const k = t.apiKeys;
const SCOPES = ["questions", "search", "documents:read"] as const;
type Scope = (typeof SCOPES)[number];

type Key = {
  id: string;
  name: string;
  prefix: string;
  account: { id: string; name: string; active: boolean };
  spaces: { id: string; name: string | null }[];
  scopes: Scope[];
  created_at: string;
  created_by: string | null;
  expires_at: string | null;
  last_used_at: string | null;
  status: "active" | "revoked" | "expired";
  usage_month: { questions: number; searches: number };
};
type Overview = {
  base_url: string;
  plan: { plan: string; name: string; monthly_requests: number; per_minute: number; max_keys: number; source: string };
  usage: { used: number; limit: number; remaining: number; resets_at: string; warning?: boolean };
  active_keys: number;
  items: Key[];
};
type Reach = {
  account: { id: string; name: string };
  spaces: { id: string; name: string }[];
  documents: number;
  ready: number;
  beyond_yours?: number;
};
type Created = Key & { key: string; base_url: string; reach: Reach | null };
type UserLite = { id: string; display_name: string; status: string; roles: string[] };
type SpaceLite = { id: string; name: string; kind: string };

function useNotice() {
  const [notice, setNotice] = useState<{ tone: "ok" | "error"; text: string } | null>(null);
  const view = notice && (
    <div className={`alert alert-${notice.tone}`} role="status">
      {notice.text}
    </div>
  );
  return { view, ok: (text: string) => setNotice({ tone: "ok", text }), error: (err: Error) => setNotice({ tone: "error", text: err.message }), clear: () => setNotice(null) };
}

export function ApiKeys() {
  const qc = useQueryClient();
  const notice = useNotice();
  const overview = useQuery({ queryKey: ["api-keys"], queryFn: () => api<Overview>("/admin/api-keys") });
  const [created, setCreated] = useState<Created | null>(null);
  const refresh = () => qc.invalidateQueries({ queryKey: ["api-keys"] });
  const revoke = useMutation({
    mutationFn: (id: string) => del(`/admin/api-keys/${id}`),
    onSuccess: () => {
      notice.ok(k.revoked);
      void refresh();
    },
    onError: notice.error,
  });
  const rotate = useMutation({
    mutationFn: (id: string) => post<Created>(`/admin/api-keys/${id}/rotate`),
    onSuccess: (c) => {
      notice.clear();
      setCreated({ ...c, reach: null });
      void refresh();
    },
    onError: notice.error,
  });
  const [editing, setEditing] = useState<string | null>(null);
  const o = overview.data;
  if (overview.isError) return <div className="alert alert-error">{k.loadError}</div>;
  if (!o) return null;
  const share = o.usage.limit ? Math.min(100, Math.round((o.usage.used / o.usage.limit) * 100)) : 0;
  const full = o.active_keys >= o.plan.max_keys;
  return (
    <div className="stack">
      <section id="reglage-api" className="card card-pad stack" aria-labelledby="api-plan-title">
        <div className="page-head">
          <h2 id="api-plan-title">{k.title}</h2>
          <span className="badge badge-ok">{k.plan(o.plan.name)}</span>
        </div>
        <p className="small muted">{k.intro}</p>
        <div className="api-meter" role="img" aria-label={k.usage(o.usage.used, o.usage.limit)}>
          <div className="api-meter-bar">
            <span style={{ width: `${share}%` }} className={share >= 90 ? "is-high" : undefined} />
          </div>
          <p className="small">
            <strong>{k.usage(o.usage.used, o.usage.limit)}</strong> · {k.resets(formatDate(o.usage.resets_at))} · {k.rate(o.plan.per_minute)}
          </p>
        </div>
        {o.usage.warning && (
          <p className="alert alert-info" role="status">
            {k.quotaWarning(o.usage.remaining, formatDate(o.usage.resets_at))}
          </p>
        )}
        <CopyField label={k.baseUrl} value={o.base_url} testId="api-base" />
        <p className="small">
          <a href={`${o.base_url}/docs`} target="_blank" rel="noreferrer">
            {k.docsLink}
          </a>
        </p>
      </section>

      {notice.view}
      {created && <Reveal created={created} onDone={() => setCreated(null)} />}

      <section id="reglage-cles-api" className="card table-wrap" aria-labelledby="api-keys-title">
        <h2 id="api-keys-title" className="card-pad">
          {k.keysTitle(o.active_keys, o.plan.max_keys)}
        </h2>
        {o.items.length === 0 ? (
          <p className="card-pad small muted">{k.none}</p>
        ) : (
          <table className="table">
            <thead>
              <tr>
                <th>{k.colName}</th>
                <th>{k.colAccount}</th>
                <th>{k.colScope}</th>
                <th>{k.colUsage}</th>
                <th>{k.colLastUsed}</th>
                <th aria-label={k.colActions} />
              </tr>
            </thead>
            <tbody>
              {o.items.map((key) => (
                <tr key={key.id} className={key.status !== "active" ? "is-muted" : undefined}>
                  <td>
                    <strong>{key.name}</strong>
                    <div className="mono small muted">{key.prefix}…</div>
                    {key.status !== "active" && <span className="badge">{k.status[key.status]}</span>}
                  </td>
                  <td>
                    {key.account.name}
                    {!key.account.active && <div className="small muted">{k.accountOff}</div>}
                  </td>
                  <td className="small">
                    {key.spaces.length ? key.spaces.map((s) => s.name ?? "?").join(", ") : k.allSpaces}
                    <div className="muted">{key.scopes.map((s) => k.scopes[s]).join(" · ")}</div>
                  </td>
                  <td className="small">{k.keyUsage(key.usage_month.questions, key.usage_month.searches)}</td>
                  <td className="small">{key.last_used_at ? formatDate(key.last_used_at, true) : k.never}</td>
                  <td>
                    {key.status === "active" && (
                      <div className="row-actions start">
                        <button className="btn btn-ghost small" type="button" onClick={() => setEditing(editing === key.id ? null : key.id)}>
                          {k.edit}
                        </button>
                        <button
                          className="btn btn-ghost small"
                          type="button"
                          disabled={rotate.isPending}
                          onClick={() => window.confirm(k.rotateConfirm(key.name)) && rotate.mutate(key.id)}
                        >
                          {k.rotate}
                        </button>
                        <button
                          className="btn btn-ghost btn-danger small"
                          type="button"
                          disabled={revoke.isPending}
                          onClick={() => window.confirm(k.revokeConfirm(key.name)) && revoke.mutate(key.id)}
                        >
                          {k.revoke}
                        </button>
                      </div>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
      {editing && o.items.some((x) => x.id === editing) && (
        <EditKey
          item={o.items.find((x) => x.id === editing)!}
          onDone={(msg) => {
            setEditing(null);
            if (msg) notice.ok(msg);
            void refresh();
          }}
        />
      )}

      {full ? (
        <p className="alert alert-info">{k.limitReached(o.plan.name, o.plan.max_keys)}</p>
      ) : (
        <NewKey
          onCreated={(c) => {
            notice.clear();
            setCreated(c);
            void refresh();
          }}
        />
      )}
    </div>
  );
}

function Reveal({ created, onDone }: { created: Created; onDone: () => void }) {
  const example = `curl -X POST ${created.base_url}/questions \\\n  -H "Authorization: Bearer ${created.key}" \\\n  -H "Content-Type: application/json" \\\n  -d '{"question": "Quelle est la procédure pour une demande d’achat ?"}'`;
  return (
    <div className="secret-reveal stack" role="status" data-testid="api-key-created">
      <p className="secret-reveal-title">{k.shownOnce}</p>
      <CopyField label={k.keyLabel(created.name)} value={created.key} />
      {created.reach ? (
        <p className="small">{k.reachSentence(created.reach.documents, created.reach.spaces.length, created.account.name)}</p>
      ) : (
        <p className="small">{k.rotated}</p>
      )}
      <CopyField label={k.tryIt} value={example} />
      <div className="row-actions start">
        <button className="btn btn-primary small" type="button" onClick={onDone}>
          {k.done}
        </button>
      </div>
    </div>
  );
}

function EditKey({ item, onDone }: { item: Key; onDone: (message?: string) => void }) {
  const notice = useNotice();
  const spaces = useQuery({ queryKey: ["spaces"], queryFn: () => api<{ items: SpaceLite[] }>("/spaces") });
  const shared = useMemo(() => (spaces.data?.items ?? []).filter((s) => s.kind !== "personnel"), [spaces.data]);
  const [name, setName] = useState(item.name);
  const [chosen, setChosen] = useState<string[]>(item.spaces.map((s) => s.id));
  const [scopes, setScopes] = useState<Scope[]>(item.scopes);
  const save = useMutation({
    mutationFn: () =>
      api<Key>(`/admin/api-keys/${item.id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name: name.trim(), space_ids: chosen, scopes }),
      }),
    onSuccess: () => onDone(k.saved),
    onError: notice.error,
  });
  const toggle = <T,>(list: T[], value: T, on: boolean) => (on ? [...list, value] : list.filter((x) => x !== value));
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (name.trim() && scopes.length) save.mutate();
  }
  return (
    <form className="card card-pad form-grid" onSubmit={submit} aria-labelledby="api-edit-title">
      <h2 id="api-edit-title" className="span-all">
        {k.editTitle(item.name)}
      </h2>
      {notice.view && <div className="span-all">{notice.view}</div>}
      <label className="field">
        <span>{k.name}</span>
        <input className="input" value={name} onChange={(e) => setName(e.target.value)} maxLength={80} required />
      </label>
      <p className="field small muted">{k.editAccount(item.account.name)}</p>
      <fieldset className="fieldset span-all">
        <legend>{k.spaces}</legend>
        <span className="small muted">{k.spacesHint}</span>
        <div className="check-grid">
          {shared.map((s) => (
            <label key={s.id} className="check">
              <input type="checkbox" checked={chosen.includes(s.id)} onChange={(e) => setChosen(toggle(chosen, s.id, e.target.checked))} />{" "}
              {s.name}
            </label>
          ))}
        </div>
      </fieldset>
      <fieldset className="fieldset span-all">
        <legend>{k.permissions}</legend>
        <div className="check-grid">
          {SCOPES.map((s) => (
            <label key={s} className="check">
              <input type="checkbox" checked={scopes.includes(s)} onChange={(e) => setScopes(toggle(scopes, s, e.target.checked))} /> {k.scopes[s]}
            </label>
          ))}
        </div>
      </fieldset>
      <div className="row-actions start span-all">
        <button className="btn btn-primary" type="submit" disabled={save.isPending || !name.trim() || !scopes.length}>
          {k.save}
        </button>
        <button className="btn btn-ghost" type="button" onClick={() => onDone()}>
          {k.cancel}
        </button>
      </div>
    </form>
  );
}

function NewKey({ onCreated }: { onCreated: (c: Created) => void }) {
  const notice = useNotice();
  const users = useQuery({ queryKey: ["users"], queryFn: () => api<{ items: UserLite[] }>("/users") });
  const spaces = useQuery({ queryKey: ["spaces"], queryFn: () => api<{ items: SpaceLite[] }>("/spaces") });
  const [name, setName] = useState("");
  const [account, setAccount] = useState("");
  const [chosen, setChosen] = useState<string[]>([]);
  const [scopes, setScopes] = useState<Scope[]>(["questions", "search", "documents:read"]);
  const [expires, setExpires] = useState("");
  const [reach, setReach] = useState<Reach | null>(null);
  const [reachError, setReachError] = useState<string | null>(null);
  const candidates = useMemo(
    () => (users.data?.items ?? []).filter((u) => u.status === "active" && u.roles.some((r) => r !== "auditor")),
    [users.data],
  );
  const shared = useMemo(() => (spaces.data?.items ?? []).filter((s) => s.kind !== "personnel"), [spaces.data]);
  const scopeKey = `${account}|${chosen.join(",")}`;

  // Portée calculée à chaque changement du compte ou des espaces : on voit ce que la clé lira avant de la créer.
  useEffect(() => {
    let alive = true;
    const timer = window.setTimeout(() => {
      post<Reach>("/admin/api-keys/reach", { account_id: account || null, space_ids: chosen })
        .then((r) => {
          if (alive) {
            setReach(r);
            setReachError(null);
          }
        })
        .catch((err: Error) => alive && (setReach(null), setReachError(err.message)));
    }, 250);
    return () => {
      alive = false;
      window.clearTimeout(timer);
    };
  }, [scopeKey]); // eslint-disable-line react-hooks/exhaustive-deps

  const create = useMutation({
    mutationFn: () =>
      post<Created>("/admin/api-keys", {
        name: name.trim(),
        account_id: account || null,
        space_ids: chosen,
        scopes,
        expires_in_days: expires ? Number(expires) : null,
      }),
    onSuccess: (c) => {
      setName("");
      setChosen([]);
      onCreated(c);
    },
    onError: notice.error,
  });
  const toggle = <T,>(list: T[], value: T, on: boolean) => (on ? [...list, value] : list.filter((x) => x !== value));
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (name.trim() && scopes.length) create.mutate();
  }
  return (
    <form id="reglage-nouvelle-cle" className="card card-pad form-grid" onSubmit={submit} aria-labelledby="api-new-title">
      <h2 id="api-new-title" className="span-all">
        {k.newTitle}
      </h2>
      {notice.view && <div className="span-all">{notice.view}</div>}
      <label className="field">
        <span>{k.name}</span>
        <input className="input" value={name} onChange={(e) => setName(e.target.value)} maxLength={80} placeholder={k.namePlaceholder} required />
      </label>
      <label className="field">
        <span>{k.account}</span>
        <select className="input" value={account} onChange={(e) => setAccount(e.target.value)}>
          <option value="">{k.accountMe}</option>
          {candidates.map((u) => (
            <option key={u.id} value={u.id}>
              {u.display_name}
            </option>
          ))}
        </select>
        <span className="small muted">{k.accountHint}</span>
      </label>
      <fieldset className="fieldset span-all">
        <legend>{k.spaces}</legend>
        <span className="small muted">{k.spacesHint}</span>
        <div className="check-grid">
          {shared.map((s) => (
            <label key={s.id} className="check">
              <input type="checkbox" checked={chosen.includes(s.id)} onChange={(e) => setChosen(toggle(chosen, s.id, e.target.checked))} />{" "}
              {s.name}
            </label>
          ))}
        </div>
      </fieldset>
      <fieldset className="fieldset span-all">
        <legend>{k.permissions}</legend>
        <div className="check-grid">
          {SCOPES.map((s) => (
            <label key={s} className="check-block">
              <input type="checkbox" checked={scopes.includes(s)} onChange={(e) => setScopes(toggle(scopes, s, e.target.checked))} />
              <span>{k.scopes[s]}</span>
              <span className="small muted">{k.scopeHints[s]}</span>
            </label>
          ))}
        </div>
      </fieldset>
      <label className="field">
        <span>{k.expires}</span>
        <select className="input" value={expires} onChange={(e) => setExpires(e.target.value)}>
          <option value="">{k.never}</option>
          <option value="30">{k.days(30)}</option>
          <option value="90">{k.days(90)}</option>
          <option value="365">{k.days(365)}</option>
        </select>
      </label>
      <div className="api-reach span-all" aria-live="polite" data-testid="api-reach">
        {reachError ? (
          <span className="small api-reach-error">{reachError}</span>
        ) : reach ? (
          <>
            <strong>{k.reachTitle}</strong>
            <span className="small">{k.reachSentence(reach.documents, reach.spaces.length, reach.account.name)}</span>
            {reach.spaces.length > 0 && <span className="small muted">{reach.spaces.map((s) => s.name).join(", ")}</span>}
            <span className="small muted">{k.reachPersonal}</span>
            {!!reach.beyond_yours && <span className="small api-reach-error">{k.beyond(reach.beyond_yours)}</span>}
          </>
        ) : (
          <span className="small muted">…</span>
        )}
      </div>
      <div className="row-actions start span-all">
        <button className="btn btn-primary" type="submit" disabled={create.isPending || !name.trim() || !scopes.length || !!reachError || !!reach?.beyond_yours}>
          {k.create}
        </button>
      </div>
    </form>
  );
}
