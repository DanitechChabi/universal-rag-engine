// « Mes comptes » (ADR-0092) : sa boîte mail, son Nextcloud, reliés par la personne elle-même et visibles
// d'elle seule. Une seule chose est demandée à la fois, et l'écran dit où trouver ce qui manque.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import { Link, useSearchParams } from "react-router";
import { api, ApiError, del, post, put } from "../api";
import { isDesktop } from "../desktop";
import { t } from "../i18n";
import { ConnectorLogo } from "./Connectors";
import { IconRefresh, IconTrash } from "./icons";

const c = t.accounts;

export type AccountKind = "imap" | "webdav";
export type Account = {
  id: string;
  kind: "imap" | "webdav";
  account: string;
  status: string;
  error: string | null;
  last_sync_at: string | null;
  documents: number;
  waiting: number;
};
export type Accounts = { allowed: boolean; can_allow: boolean; max: number; items: Account[] };
type Provider = { known: boolean; id?: string; name?: string; app_password?: boolean; help_url?: string | null; blocked?: string | null };
/** Où en est un compte : lecture en cours, prêt, ou à reconnecter. */
export function accountState(a: Account): { tone: "busy" | "ok" | "error"; text: string; ratio: number | null } {
  if (a.status === "error") return { tone: "error", text: a.error ?? c.state.refused, ratio: null };
  if (!a.last_sync_at) return { tone: "busy", text: c.state.opening, ratio: null };
  if (a.waiting > 0) {
    const done = Math.max(0, a.documents - a.waiting);
    return { tone: "busy", text: c.state.reading(done, a.documents), ratio: a.documents ? done / a.documents : 0 };
  }
  return { tone: "ok", text: c.state.ready(a.kind, a.documents), ratio: null };
}

export const looksLikeAddress = (v: string) => /^[^\s@]+@[^\s@]+\.[^\s@.]{2,}$/.test(v.trim());

const message = (e: unknown) => (e instanceof ApiError ? e.message : t.errors.generic);
/** Lien vers un site : dans la fenêtre de bureau, il s'ouvre dans le navigateur de l'ordinateur. */
const external = () => (isDesktop() ? {} : { target: "_blank", rel: "noreferrer" });

export const useAccounts = (enabled = true) =>
  useQuery({
    queryKey: ["my-connections"],
    queryFn: () => api<Accounts>("/me/connections"),
    enabled,
    refetchInterval: (q) => (q.state.data?.items.some((a) => accountState(a).tone === "busy") ? 3000 : false),
  });

// ---------------------------------------------------------------- étapes

function Step({ n, title, children, done = false }: { n: number; title: ReactNode; children?: ReactNode; done?: boolean }) {
  return (
    <li className={`acc-step ${done ? "is-done" : ""}`}>
      <span className="acc-step-n" aria-hidden>
        {done ? "✓" : n}
      </span>
      <div className="acc-step-body">
        <div className="acc-step-title">{title}</div>
        {children}
      </div>
    </li>
  );
}

function Failure({ error }: { error: unknown }) {
  return error ? (
    <div className="alert alert-error" role="alert">
      {message(error)}
    </div>
  ) : null;
}

// ---------------------------------------------------------------- boîte mail

function MailForm({ initial, onDone }: { initial: string; onDone: (text: string) => void }) {
  const [address, setAddress] = useState(initial);
  const [asked, setAsked] = useState(looksLikeAddress(initial) ? initial : "");
  const [password, setPassword] = useState("");
  const [host, setHost] = useState("");
  const [days, setDays] = useState("365");
  const [newsletters, setNewsletters] = useState(false);
  // Le fournisseur est reconnu dès que l'adresse est complète, sans bouton « Suivant ».
  useEffect(() => {
    const value = address.trim().toLowerCase();
    const timer = window.setTimeout(() => setAsked(looksLikeAddress(value) ? value : ""), 350);
    return () => window.clearTimeout(timer);
  }, [address]);
  const provider = useQuery({
    queryKey: ["mail-provider", asked],
    queryFn: () => api<Provider>(`/me/connections/mail/provider?address=${encodeURIComponent(asked)}`),
    enabled: asked !== "",
    staleTime: Infinity,
  });
  const p = provider.data;
  const connect = useMutation({
    mutationFn: () =>
      post<{ id: string; message: string }>("/me/connections/mail", {
        address: address.trim(),
        password,
        host: host.trim() || null,
        days: Number(days),
        newsletters,
      }),
    onSuccess: () => onDone(c.mail.done(address.trim())),
  });
  const ready = asked !== "" && !!p && !p.blocked;
  const needsHost = connect.error instanceof ApiError && connect.error.code === "connections.failed" && !p?.known;

  function submit(e: FormEvent) {
    e.preventDefault();
    if (ready && password && !connect.isPending) connect.mutate();
  }

  let n = 1;
  return (
    <form className="acc-form" onSubmit={submit} aria-label={c.mail.title}>
      <ol className="acc-steps">
        <Step n={n++} title={<label htmlFor="acc-address">{c.mail.address}</label>} done={ready}>
          <input
            id="acc-address"
            className="input"
            type="email"
            autoComplete="email"
            inputMode="email"
            placeholder={c.mail.addressExample}
            value={address}
            autoFocus
            onChange={(e) => setAddress(e.target.value)}
          />
          {p?.known && !p.blocked && <p className="small acc-known">{c.mail.known(p.name!)}</p>}
          {p?.blocked && (
            <div className="alert alert-warn small" role="alert">
              {p.blocked}{" "}
              {p.help_url && (
                <a href={p.help_url} {...external()}>
                  {c.mail.why}
                </a>
              )}
            </div>
          )}
        </Step>
        {ready && p.app_password && (
          <Step n={n++} title={c.mail.appPassword(p.name!)}>
            <p className="small muted">{c.mail.appPasswordWhy(p.id!)}</p>
            {p.help_url && (
              <a className="btn small" href={p.help_url} {...external()}>
                {c.mail.appPasswordOpen(p.name!)}
              </a>
            )}
          </Step>
        )}
        {ready && (
          <Step n={n++} title={<label htmlFor="acc-password">{p.app_password ? c.mail.pasteCode : c.mail.password}</label>}>
            <input
              id="acc-password"
              className="input"
              type="password"
              autoComplete="off"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
            <p className="small muted">{c.mail.passwordKept}</p>
          </Step>
        )}
      </ol>
      {ready && (
        <>
          <details className="acc-more" open={needsHost || undefined}>
            <summary>{c.mail.options}</summary>
            <div className="acc-options">
              <div className="field">
                <label htmlFor="acc-days">{c.mail.days}</label>
                <select id="acc-days" className="input" value={days} onChange={(e) => setDays(e.target.value)}>
                  {Object.entries(c.mail.dayOptions).map(([v, label]) => (
                    <option key={v} value={v}>
                      {label}
                    </option>
                  ))}
                </select>
              </div>
              {!p.known && (
                <div className="field">
                  <label htmlFor="acc-host">{c.mail.host}</label>
                  <input id="acc-host" className="input" value={host} placeholder={c.mail.hostExample} onChange={(e) => setHost(e.target.value)} />
                  <span className="small muted">{c.mail.hostHelp}</span>
                </div>
              )}
              <label className="check span-all">
                <input type="checkbox" checked={newsletters} onChange={(e) => setNewsletters(e.target.checked)} /> {c.mail.newsletters}
              </label>
            </div>
          </details>
          <Failure error={connect.error} />
          <div className="acc-actions">
            <button className="btn btn-primary" type="submit" disabled={!password || connect.isPending}>
              {connect.isPending && <span className="spinner" aria-hidden />}
              {connect.isPending ? c.checking : c.mail.submit}
            </button>
          </div>
        </>
      )}
    </form>
  );
}

// ---------------------------------------------------------------- Nextcloud

function NextcloudForm({ initial, onDone }: { initial: string; onDone: (text: string) => void }) {
  const [url, setUrl] = useState(initial.includes("@") ? initial.slice(initial.lastIndexOf("@") + 1) : initial);
  const [manual, setManual] = useState(false);
  const [flow, setFlow] = useState<{ login_url: string; ticket: string } | null>(null);
  const [failure, setFailure] = useState<unknown>(null);
  const done = useRef(onDone);
  done.current = onDone;

  const start = useMutation({
    mutationFn: () => post<{ login_url: string; ticket: string }>("/me/connections/nextcloud/start", { url: url.trim() }),
    onMutate: () => setFailure(null),
    onSuccess: setFlow,
    onError: setFailure,
  });
  // L'accord se donne dans la page Nextcloud : on demande toutes les deux secondes et demie s'il est là.
  useEffect(() => {
    if (!flow) return;
    let stopped = false;
    let timer = 0;
    const ask = async () => {
      try {
        const r = await post<{ state: "waiting" | "connected" }>("/me/connections/nextcloud/wait", { ticket: flow.ticket });
        if (stopped) return;
        if (r.state === "connected") return done.current(c.cloud.done);
      } catch (e) {
        if (stopped) return;
        // Coupure passagère (téléphone passé dans une autre application) : on continue d'attendre.
        if (e instanceof ApiError && e.status >= 400 && e.status < 500) {
          setFailure(e);
          return setFlow(null);
        }
      }
      timer = window.setTimeout(ask, 2500);
    };
    timer = window.setTimeout(ask, 2500);
    return () => {
      stopped = true;
      window.clearTimeout(timer);
    };
  }, [flow]);

  const connect = useMutation({
    mutationFn: (f: FormData) =>
      post("/me/connections/nextcloud", {
        url: url.trim(),
        login: String(f.get("login") ?? ""),
        password: String(f.get("password") ?? ""),
        folder: String(f.get("folder") ?? ""),
      }),
    onMutate: () => setFailure(null),
    onSuccess: () => onDone(c.cloud.done),
    onError: setFailure,
  });

  const address = (
    <input
      id="acc-url"
      className="input"
      inputMode="url"
      autoCapitalize="none"
      autoCorrect="off"
      spellCheck={false}
      placeholder={c.cloud.urlExample}
      value={url}
      autoFocus
      readOnly={flow !== null}
      onChange={(e) => setUrl(e.target.value)}
    />
  );
  if (manual) {
    return (
      <form
        className="acc-form"
        aria-label={c.cloud.title}
        onSubmit={(e) => {
          e.preventDefault();
          connect.mutate(new FormData(e.currentTarget));
        }}
      >
        <div className="acc-options">
          <div className="field span-all">
            <label htmlFor="acc-url">{c.cloud.url}</label>
            {address}
          </div>
          <div className="field">
            <label htmlFor="acc-login">{c.cloud.login}</label>
            <input id="acc-login" name="login" className="input" autoComplete="off" autoCapitalize="none" required />
          </div>
          <div className="field">
            <label htmlFor="acc-pass">{c.cloud.password}</label>
            <input id="acc-pass" name="password" type="password" className="input" autoComplete="off" required />
          </div>
          <div className="field span-all">
            <label htmlFor="acc-folder">{c.cloud.folder}</label>
            <input id="acc-folder" name="folder" className="input" placeholder={c.cloud.folderExample} />
          </div>
        </div>
        <Failure error={failure} />
        <div className="acc-actions">
          <button className="btn btn-primary" type="submit" disabled={!url.trim() || connect.isPending}>
            {connect.isPending && <span className="spinner" aria-hidden />}
            {connect.isPending ? c.checking : c.cloud.submit}
          </button>
          <button className="btn btn-ghost" type="button" onClick={() => setManual(false)}>
            {c.cloud.back}
          </button>
        </div>
      </form>
    );
  }
  return (
    <form
      className="acc-form"
      aria-label={c.cloud.title}
      onSubmit={(e) => {
        e.preventDefault();
        if (url.trim() && !flow) start.mutate();
      }}
    >
      <ol className="acc-steps">
        <Step n={1} title={<label htmlFor="acc-url">{c.cloud.url}</label>} done={flow !== null}>
          {address}
          {!flow && (
            <div className="acc-actions">
              <button className="btn btn-primary" type="submit" disabled={!url.trim() || start.isPending}>
                {start.isPending && <span className="spinner" aria-hidden />}
                {start.isPending ? c.checking : c.cloud.next}
              </button>
              <button className="btn btn-ghost" type="button" onClick={() => setManual(true)}>
                {c.cloud.manual}
              </button>
            </div>
          )}
        </Step>
        {flow && (
          <Step n={2} title={c.cloud.approve}>
            <p className="small muted">{c.cloud.approveHint}</p>
            <div className="acc-actions">
              <a className="btn btn-primary" href={flow.login_url} {...external()}>
                {c.cloud.open}
              </a>
              <button className="btn btn-ghost" type="button" onClick={() => setFlow(null)}>
                {t.common.cancel}
              </button>
            </div>
            <p className="small acc-waiting" role="status">
              <span className="spinner" aria-hidden /> {c.cloud.waiting}
            </p>
          </Step>
        )}
      </ol>
      <Failure error={failure} />
    </form>
  );
}

// ---------------------------------------------------------------- comptes reliés

function AccountRow({ a, onReconnect, onRemoved }: { a: Account; onReconnect: () => void; onRemoved: (text: string) => void }) {
  const qc = useQueryClient();
  const refresh = () => void qc.invalidateQueries({ queryKey: ["my-connections"] });
  const [confirming, setConfirming] = useState(false);
  const sync = useMutation({ mutationFn: () => post(`/me/connections/${a.id}/sync`), onSettled: refresh });
  const remove = useMutation({
    mutationFn: () => del(`/me/connections/${a.id}`),
    onSuccess: () => {
      onRemoved(c.removed(a.account));
      refresh();
    },
  });
  const state = accountState(a);
  return (
    <li className={`acc-row is-${state.tone}`}>
      <ConnectorLogo kind={a.kind} size="md" />
      <div className="acc-row-text">
        <strong title={a.account}>{a.account}</strong>
        <span className={`small ${state.tone === "error" ? "acc-error" : "muted"}`} role="status">
          {state.text}
        </span>
        {state.tone === "busy" && (
          <span className={`acc-bar ${state.ratio === null ? "is-unknown" : ""}`} aria-hidden>
            <span style={state.ratio === null ? undefined : { width: `${Math.max(4, Math.round(state.ratio * 100))}%` }} />
          </span>
        )}
      </div>
      <div className="acc-row-actions">
        {state.tone === "error" ? (
          <button className="btn small btn-primary" type="button" onClick={onReconnect}>
            {c.reconnect}
          </button>
        ) : (
          <button
            className="icon-btn"
            type="button"
            title={c.refresh}
            aria-label={c.refreshOf(a.account)}
            disabled={sync.isPending || state.tone === "busy"}
            onClick={() => sync.mutate()}
          >
            <IconRefresh />
          </button>
        )}
        <button className="icon-btn" type="button" title={c.remove} aria-label={c.removeOf(a.account)} onClick={() => setConfirming(true)}>
          <IconTrash />
        </button>
      </div>
      {confirming && (
        <div className="acc-confirm" role="alertdialog" aria-label={c.removeOf(a.account)}>
          <p className="small">{c.removeConfirm}</p>
          <div className="acc-actions">
            <button className="btn small btn-danger" type="button" autoFocus disabled={remove.isPending} onClick={() => remove.mutate()}>
              {c.remove}
            </button>
            <button className="btn small btn-ghost" type="button" onClick={() => setConfirming(false)}>
              {t.common.cancel}
            </button>
          </div>
          <Failure error={remove.error} />
        </div>
      )}
    </li>
  );
}

/** Questions qui montrent ce qu'une boîte mail apporte : un geste, et la question est prête. */
function TryIt({ kind }: { kind: "imap" | "webdav" }) {
  return (
    <div className="acc-try">
      <span className="small muted">{c.tryIt}</span>
      {c.questions[kind].map((q) => (
        <Link key={q} className="chip" to="/" state={{ fresh: Date.now(), draft: q }}>
          {q}
        </Link>
      ))}
    </div>
  );
}

// ---------------------------------------------------------------- carte

const TILES: AccountKind[] = ["imap", "webdav"];

export function PersonalAccounts() {
  const qc = useQueryClient();
  const [params, setParams] = useSearchParams();
  const accounts = useAccounts();
  const asked = params.get("compte") as AccountKind | null;
  const [open, setOpen] = useState<AccountKind | null>(asked && TILES.includes(asked) ? asked : null);
  const [initial, setInitial] = useState("");
  const [notice, setNotice] = useState<string | null>(null);
  const panel = useRef<HTMLDivElement>(null);
  const card = useRef<HTMLElement>(null);
  const allow = useMutation({
    mutationFn: () => put("/admin/settings/personal-connections", { enabled: true }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["my-connections"] }),
  });
  useEffect(() => {
    if (open) panel.current?.scrollIntoView?.({ block: "nearest", behavior: "smooth" });
  }, [open]);
  const d = accounts.data;
  if (!d) return accounts.isError ? null : <div className="settings-skeleton acc-skeleton" aria-hidden />;

  function choose(kind: AccountKind | null, value = "") {
    setNotice(null);
    setInitial(value);
    setOpen(kind);
    if (params.has("compte")) {
      params.delete("compte");
      setParams(params, { replace: true });
    }
  }
  function finish(text: string) {
    choose(null);
    setNotice(text);
    // Le formulaire vient de se fermer : la confirmation est amenée sous les yeux.
    window.requestAnimationFrame(() => card.current?.scrollIntoView?.({ block: "start", behavior: "smooth" }));
    void qc.invalidateQueries({ queryKey: ["my-connections"] });
  }
  const full = d.items.length >= d.max;
  const ready = d.items.find((a) => accountState(a).tone === "ok" && a.documents > 0);

  return (
    <section ref={card} id="reglage-mes-comptes" className="settings-card accounts-card" aria-labelledby="accounts-title">
      <header className="settings-card-head">
        <h2 id="accounts-title">{c.title}</h2>
        <p className="small muted">{c.intro}</p>
      </header>
      {notice && (
        <div className="alert alert-ok" role="status">
          {notice}
        </div>
      )}
      {d.items.length > 0 && (
        <ul className="acc-list" aria-label={c.connected}>
          {d.items.map((a) => (
            <AccountRow key={a.id} a={a} onReconnect={() => choose(a.kind, a.account)} onRemoved={setNotice} />
          ))}
        </ul>
      )}
      {ready && !open && <TryIt kind={ready.kind} />}
      <div className="acc-tiles" role="group" aria-label={c.add}>
        {TILES.map((kind) => {
          const closed = !d.allowed || full;
          return (
            <button
              key={kind}
              type="button"
              className="acc-tile"
              aria-expanded={open === kind}
              aria-controls="acc-panel"
              disabled={closed}
              onClick={() => choose(open === kind ? null : kind)}
            >
              <ConnectorLogo kind={kind} size="md" />
              <span>
                <strong>{c.tiles[kind].name}</strong>
                <span className="small muted">{c.tiles[kind].desc}</span>
              </span>
            </button>
          );
        })}
      </div>
      {!d.allowed &&
        (d.can_allow ? (
          <div className="acc-closed">
            <p className="small">{c.closedAdmin}</p>
            <button className="btn btn-primary small" type="button" disabled={allow.isPending} onClick={() => allow.mutate()}>
              {c.allow}
            </button>
            <Failure error={allow.error} />
          </div>
        ) : (
          <p className="small muted acc-closed">{c.closed}</p>
        ))}
      {d.allowed && full && <p className="small muted acc-closed">{c.full(d.max)}</p>}
      <div id="acc-panel" ref={panel}>
        {open && (
          <div className="acc-panel" key={`${open}:${initial}`}>
            <div className="acc-panel-head">
              <h3>{c.tiles[open].title}</h3>
              <button className="btn btn-ghost small" type="button" onClick={() => choose(null)}>
                {t.common.close}
              </button>
            </div>
            {open === "imap" && <MailForm initial={initial} onDone={finish} />}
            {open === "webdav" && <NextcloudForm initial={initial} onDone={finish} />}
          </div>
        )}
      </div>
      <p className="small muted acc-promise">{c.promise}</p>
    </section>
  );
}
