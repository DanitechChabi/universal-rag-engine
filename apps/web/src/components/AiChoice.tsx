// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Choisir l'IA en mots simples (ADR-0094) : en ligne, sur cet ordinateur, ou son propre compte. Le trajet
// des questions est dessiné : on voit ce qui sort, ou que rien ne sort, avant de choisir.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import { api, ApiError, del, post, put } from "../api";
import { isDesktop } from "../desktop";
import { t } from "../i18n";
import { DOWNLOAD_URL } from "./DesktopOnly";
import { IconCheck, IconChevron, IconDocuments, IconGlobe, IconKey, IconLock, IconModel } from "./icons";

const c = t.aiChoice;

type Choice = "online" | "computer" | "custom";
type Answering = { name: string; provider: string; kind: string; locality: "local" | "external"; this_computer: boolean };
type ChoiceData = { choice: Choice; models: Answering[]; account: { provider: string; model: string } | null };
export type LocalModel = { id: string; size: number; done: number; right: number; memory: number; fits: boolean };
export type LocalStatus =
  | { available: false }
  | {
      available: true;
      state: "absent" | "downloading" | "testing" | "ready" | "error";
      message: string | null;
      pct: number | null;
      model: string | null;
      speed: number | null;
      careful?: boolean;
      memory: number;
      recommended: string | null;
      choices: LocalModel[];
    };

const fr = (v: number, digits = 1) => v.toLocaleString("fr-FR", { maximumFractionDigits: digits });
/** Taille d'un téléchargement, comme l'affichent les sites : 1,2 Go. */
export const size = (bytes: number) => (bytes >= 1e9 ? `${fr(bytes / 1e9)} Go` : `${fr(bytes / 1e6, 0)} Mo`);
/** Mémoire d'un ordinateur, comme sur sa boîte : « 8 Go », même si le système en annonce 7,8. */
export const memory = (bytes: number) => `${Math.round(bytes / 1024 ** 3)} Go`;
/** Mémoire demandée : un seuil de 14 Go veut dire, en magasin, un ordinateur de 16 Go. */
export const sold = (bytes: number) => `${Math.ceil(bytes / 1024 ** 3 / 8) * 8} Go`;

/** Une vitesse que l'on se représente : on lit en silence environ quatre mots par seconde. */
export function feel(speed: number): string {
  return speed >= 4.5 ? c.local.feel.fast : speed >= 2.5 ? c.local.feel.steady : c.local.feel.slow;
}

const message = (e: unknown) => (e instanceof ApiError ? e.message : t.errors.generic);
const external = () => (isDesktop() ? {} : { target: "_blank", rel: "noreferrer" });

export function AiChoice({ onChange }: { onChange: () => void }) {
  const qc = useQueryClient();
  const [notice, setNotice] = useState<string | null>(null);
  const [wantsLocal, setWantsLocal] = useState(false);
  const data = useQuery({ queryKey: ["ai-choice"], queryFn: () => api<ChoiceData>("/admin/ai/choice") });
  const local = useQuery({
    queryKey: ["ai-local"],
    queryFn: () => api<LocalStatus>("/admin/ai/local"),
    refetchInterval: (q) => {
      const s = q.state.data;
      return s?.available && (s.state === "downloading" || s.state === "testing") ? 1000 : false;
    },
  });
  const refresh = () => {
    void qc.invalidateQueries({ queryKey: ["ai-choice"] });
    onChange();
  };
  const set = useMutation({
    mutationFn: (choice: "online" | "computer") => put("/admin/ai/choice", { choice }),
    onSuccess: (_, choice) => {
      setNotice(c.saved(choice === "online"));
      refresh();
    },
  });
  // Installation terminée : les IA disponibles ont changé.
  const state = local.data?.available ? local.data.state : null;
  const before = useRef(state);
  useEffect(() => {
    if (before.current && before.current !== state && state === "ready") refresh();
    before.current = state;
  });

  const d = data.data;
  const l = local.data;
  if (!d || !l) return data.isError || local.isError ? null : <div className="card card-pad ai-choice is-loading" aria-hidden />;

  const here = l.available;
  const hasLocal = d.models.some((m) => m.locality === "local");
  const hasOnline = d.models.some((m) => m.locality === "external");
  const possible = here || hasLocal; // un serveur a son modèle, ou pas : rien à installer d'ici
  const computer = d.choice === "computer";

  function pick(choice: "online" | "computer") {
    setNotice(null);
    if (choice === "computer" && !hasLocal) return setWantsLocal(true);
    if (d!.choice !== choice) set.mutate(choice);
  }

  return (
    <section id="reglage-choix-ia" className="card card-pad ai-choice" aria-labelledby="ai-choice-title">
      <div>
        <h2 id="ai-choice-title">{c.title}</h2>
        <p className="muted">{c.intro}</p>
      </div>

      <div className="ai-cards" role="radiogroup" aria-labelledby="ai-choice-title">
        <Card
          icon={<IconGlobe />}
          title={c.online}
          facts={c.onlineFacts}
          checked={d.choice === "online"}
          disabled={!hasOnline || set.isPending}
          note={hasOnline ? null : c.noOnline}
          onPick={() => pick("online")}
        />
        <Card
          icon={<IconModel />}
          title={here || !hasLocal ? c.computer : c.server}
          facts={here || !hasLocal ? c.computerFacts : c.serverFacts}
          checked={computer && hasLocal}
          disabled={!possible || set.isPending}
          note={!possible ? <a href={DOWNLOAD_URL} {...external()}>{c.windowsOnly}</a> : hasLocal ? null : c.installFirst}
          onPick={() => pick("computer")}
        />
      </div>

      <Route online={!computer} server={!here && hasLocal} />

      {notice && <div className="alert alert-ok" role="status">{notice}</div>}
      {set.error && <div className="alert alert-error" role="alert">{message(set.error)}</div>}
      {d.choice === "custom" && <p className="small muted">{c.custom}</p>}
      {d.choice === "online" && here && l.state === "ready" && <p className="ai-relay"><IconCheck /> {c.relay}</p>}
      {computer && hasLocal && <p className="small muted">{c.stops}</p>}

      {here && (
        <LocalAI
          status={l}
          asked={wantsLocal}
          last={computer}
          onChanged={() => {
            void qc.invalidateQueries({ queryKey: ["ai-local"] });
            refresh();
          }}
        />
      )}

      <Account
        account={d.account}
        onSaved={(text) => {
          setNotice(text);
          refresh();
        }}
      />
    </section>
  );
}

function Card(p: { icon: ReactNode; title: string; facts: string[]; checked: boolean; disabled: boolean; note: ReactNode; onPick: () => void }) {
  return (
    <div className={`ai-card ${p.checked ? "is-on" : ""} ${p.disabled ? "is-off" : ""}`}>
      <button type="button" role="radio" aria-checked={p.checked} disabled={p.disabled} className="ai-card-pick" onClick={p.onPick}>
        <span className="ai-card-ico">{p.icon}</span>
        <span className="ai-card-title">{p.title}</span>
        <span className="ai-card-mark">{p.checked && <IconCheck />}</span>
        <span className="ai-card-facts">
          {p.facts.map((f) => (
            <span key={f}>{f}</span>
          ))}
        </span>
      </button>
      {p.note && <p className="ai-card-note small">{p.note}</p>}
    </div>
  );
}

/** Le trajet de vos questions : la ligne va jusqu'à l'IA en ligne, ou s'arrête au bord de l'ordinateur. */
function Route({ online, server }: { online: boolean; server: boolean }) {
  return (
    <figure className={`ai-route ${online ? "is-online" : "is-here"}`}>
      <div className="ai-route-line" aria-hidden>
        <span className="ai-stop"><IconDocuments /><b>{c.routeDocs}</b></span>
        <i className="ai-leg" />
        <span className="ai-stop"><IconModel /><b>{server ? c.routeServer : c.routeHere}</b></span>
        <i className="ai-leg is-out">{!online && <span className="ai-shut"><IconLock /></span>}</i>
        <span className="ai-stop is-far"><IconGlobe /><b>{c.routeOnline}</b></span>
      </div>
      <figcaption className="small">
        <span className="visually-hidden">{c.route} : </span>
        {online ? c.routeOnlineText : server ? c.routeServerText : c.routeHereText}
      </figcaption>
    </figure>
  );
}

// ---------------------------------------------------------------- IA de cet ordinateur

type Ready = Extract<LocalStatus, { available: true }>;

function LocalAI({ status: s, asked, last, onChanged }: { status: Ready; asked: boolean; last: boolean; onChanged: () => void }) {
  const l = c.local;
  const box = useRef<HTMLDivElement>(null);
  const [picked, setPicked] = useState<string | null>(null);
  const run = useMutation({ mutationFn: (fn: () => Promise<unknown>) => fn(), onSettled: onChanged });
  useEffect(() => {
    if (asked) box.current?.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }, [asked]);
  const current = s.choices.find((x) => x.id === s.model);
  const choice = s.choices.find((x) => x.id === (picked ?? s.recommended ?? s.choices.find((x) => x.done > 0)?.id));
  const busy = s.state === "downloading" || s.state === "testing";
  const start = (id: string) => run.mutate(() => post("/admin/ai/local", { model: id }));

  if (busy) {
    const target = s.choices.find((x) => x.id !== s.model && x.done > 0 && x.done < x.size) ?? choice;
    const total = target?.size ?? 0;
    return (
      <div className="ai-local" ref={box} role="status">
        <h3>{s.state === "testing" ? l.testing : l.downloading}</h3>
        <span
          className={`acc-bar ${s.state === "testing" ? "is-unknown" : ""}`}
          role="progressbar"
          aria-label={l.downloading}
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={s.state === "testing" ? undefined : Math.round(s.pct ?? 0)}
        >
          <span style={s.state === "testing" ? undefined : { width: `${s.pct ?? 0}%` }} />
        </span>
        {s.state === "downloading" && (
          <div className="ai-local-foot">
            <span className="small muted">
              {l.of(size(((s.pct ?? 0) / 100) * total), size(total))}. {s.message ?? l.goOn}
            </span>
            <button type="button" className="btn small" onClick={() => run.mutate(() => post("/admin/ai/local/cancel"))}>{l.pause}</button>
          </div>
        )}
      </div>
    );
  }

  if (s.state === "ready" && current) {
    const others = s.choices.filter((x) => x.id !== current.id && x.fits);
    return (
      <div className="ai-local is-ready" ref={box}>
        <h3><IconCheck /> {l.ready}</h3>
        <p className="small">
          {s.speed != null && l.speed(fr(Math.min(s.speed, 60)), feel(s.speed))} {s.careful ? l.careful : l.start}
        </p>
        <div className="ai-local-actions">
          {others.map((x) => (
            <button key={x.id} type="button" className="btn small" onClick={() => start(x.id)}>{l.change(l.names[x.id] ?? x.id, size(x.size))}</button>
          ))}
          <button
            type="button"
            className="btn btn-ghost btn-danger small"
            disabled={run.isPending}
            onClick={() => window.confirm(l.confirmRemove(size(current.size), last)) && run.mutate(() => del("/admin/ai/local"))}
          >
            {l.remove}
          </button>
        </div>
      </div>
    );
  }

  if (!s.recommended) return <p className="small muted">{l.none(memory(s.memory))}</p>;
  const paused = choice && choice.done > 0 && choice.done < choice.size;
  return (
    <div className={`ai-local ${asked ? "is-asked" : ""}`} ref={box}>
      <h3>{l.title}</h3>
      <p className="small muted">{l.intro}</p>
      {s.state === "error" && s.message && <div className="alert alert-error" role="alert">{s.message}</div>}
      {run.error && <div className="alert alert-error" role="alert">{message(run.error)}</div>}
      <div className="ai-sizes" role="radiogroup" aria-label={l.title}>
        {s.choices.map((x) => (
          <button
            key={x.id}
            type="button"
            role="radio"
            aria-checked={choice?.id === x.id}
            disabled={!x.fits}
            className="ai-size"
            onClick={() => setPicked(x.id)}
          >
            <span className="ai-size-name">
              {l.names[x.id] ?? x.id}
              {x.id === s.recommended && <span className="badge badge-ok">{l.advised}</span>}
            </span>
            <span className="small muted">{x.fits ? x.right > 0 && l.right(x.right) : l.tooBig(sold(x.memory), memory(s.memory))}</span>
          </button>
        ))}
      </div>
      {choice && (
        <div>
          <button type="button" className="btn btn-primary" disabled={run.isPending} onClick={() => start(choice.id)}>
            {s.state === "error" && !paused ? l.retry : paused ? l.resume(size(choice.size - choice.done)) : l.install(size(choice.size))}
          </button>
        </div>
      )}
    </div>
  );
}

// ---------------------------------------------------------------- son propre compte

/** Page officielle où chaque service donne ses clés d'API. */
export const SERVICES = [
  { kind: "mistral", name: "Mistral", keys: "https://console.mistral.ai/api-keys" },
  { kind: "gemini", name: "Gemini", keys: "https://aistudio.google.com/apikey" },
  { kind: "openai", name: "OpenAI", keys: "https://platform.openai.com/api-keys" },
  { kind: "anthropic", name: "Claude", keys: "https://console.anthropic.com/settings/keys" },
  { kind: "groq", name: "Groq", keys: "https://console.groq.com/keys" },
  { kind: "openrouter", name: "OpenRouter", keys: "https://openrouter.ai/settings/keys" },
] as const;

/** Relier son compte chez un fournisseur d'IA. ``usage: "code"`` (ADR-0100) : pour le code seulement. */
export function Account({ account, onSaved, usage }: { account: ChoiceData["account"]; onSaved: (text: string | null) => void; usage?: "code" }) {
  const k = t.codeAi;
  const a = usage
    ? { ...c.account, open: k.open, hint: k.openHint, title: k.formTitle, terms: k.terms, active: k.active, remove: k.remove, confirmRemove: k.confirmRemove, saved: k.saved }
    : c.account;
  const [open, setOpen] = useState(false);
  const [kind, setKind] = useState<string | null>(null);
  const [key, setKey] = useState("");
  const [model, setModel] = useState("");
  const service = SERVICES.find((x) => x.kind === kind);
  const check = useMutation({
    mutationFn: () => post<{ models: string[]; advised: string }>("/admin/ai/account", { kind, api_key: key.trim(), usage }),
    onSuccess: (r) => setModel(r.advised),
  });
  const use = useMutation({
    mutationFn: () => post("/admin/ai/account", { kind, api_key: key.trim(), model, usage }),
    onSuccess: () => {
      onSaved(a.saved(service?.name ?? ""));
      close();
    },
  });
  const remove = useMutation({ mutationFn: () => (usage ? put("/admin/ai/code-model", {}) : del("/admin/ai/account")), onSuccess: () => onSaved(null) });
  function close() {
    setOpen(false);
    setKind(null);
    setKey("");
    check.reset();
    use.reset();
  }
  function submit(e: FormEvent) {
    e.preventDefault();
    if (check.data) use.mutate();
    else if (key.trim().length >= 8) check.mutate();
  }

  if (!open)
    return account ? (
      <div className="ai-account-row">
        <span className="ai-card-ico"><IconKey /></span>
        <p>{a.active(account.provider, account.model)}</p>
        <button type="button" className="btn btn-ghost small" disabled={remove.isPending} onClick={() => window.confirm(a.confirmRemove) && remove.mutate()}>{a.remove}</button>
      </div>
    ) : (
      <button type="button" className="ai-account-row is-button" onClick={() => setOpen(true)}>
        <span className="ai-card-ico"><IconKey /></span>
        <span>
          <strong>{a.open}</strong>
          <span className="small muted">{a.hint}</span>
        </span>
        <IconChevron />
      </button>
    );
  return (
    <form className="ai-account" onSubmit={submit} aria-label={a.title}>
      <div className="acc-panel-head">
        <h3>{a.title}</h3>
        <button type="button" className="btn btn-ghost small" onClick={close}>{a.cancel}</button>
      </div>
      <fieldset className="ai-services">
        <legend>{a.service}</legend>
        {SERVICES.map((x) => (
          <button
            key={x.kind}
            type="button"
            className="chip"
            aria-pressed={kind === x.kind}
            onClick={() => {
              setKind(x.kind);
              check.reset();
              use.reset();
            }}
          >
            {x.name}
          </button>
        ))}
      </fieldset>
      {service && (
        <div className="field">
          <label htmlFor={`ai-key${usage ?? ""}`}>{a.key}</label>
          <input
            id={`ai-key${usage ?? ""}`}
            className="input mono"
            type="password"
            autoComplete="off"
            spellCheck={false}
            value={key}
            autoFocus
            onChange={(e) => {
              setKey(e.target.value);
              check.reset();
              use.reset();
            }}
          />
          <p className="small muted">
            <a href={service.keys} {...external()}>{a.where}</a>. {a.keyHelp}
          </p>
        </div>
      )}
      {check.data && (
        <div className="field">
          <label htmlFor={`ai-model${usage ?? ""}`}>{a.model}</label>
          <select id={`ai-model${usage ?? ""}`} className="input" value={model} onChange={(e) => setModel(e.target.value)}>
            <option value={check.data.advised}>{a.advised(check.data.advised)}</option>
            {check.data.models.filter((x) => x !== check.data!.advised).map((x) => (
              <option key={x} value={x}>{x}</option>
            ))}
          </select>
          <p className="small muted">{a.terms}</p>
        </div>
      )}
      {(check.error || use.error) && <div className="alert alert-error" role="alert">{message(use.error ?? check.error)}</div>}
      {service && (
        <div>
          <button className="btn btn-primary" type="submit" disabled={key.trim().length < 8 || check.isPending || use.isPending}>
            {use.isPending ? a.trying : check.isPending ? a.checking : check.data ? a.use : a.check}
          </button>
        </div>
      )}
    </form>
  );
}
