// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Être aidé par l'équipe Ragoria (ADR-0136). Deux gestes que rien ne mélange : écrire, et partager l'état de
// l'installation. Avant l'accord, la fiche s'affiche telle que l'équipe la lira ; on peut aussi la copier et l'envoyer soi-même.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useId, useRef, useState, type FormEvent } from "react";
import { Link, useLocation, useSearchParams } from "react-router";
import { api, ApiError, post, put } from "../api";
import { ago, sheet, sheetText, type Data, type News, type Thread } from "../assistance";
import { ORG_ADMIN, useAuth } from "../auth";
import { t } from "../i18n";
import { copyText } from "../markdown";
import { IconAlert, IconCheck, IconChevron, IconCopy, IconLock, IconMail, IconShield, IconTrash } from "./icons";
import { LoadError } from "./ui";

const a = t.assistance;
const KEY = ["assistance"];
const NEWS = [...KEY, "message"];
type Say = (notice: { tone: "ok" | "error"; text: string } | null) => void;
const said = (e: Error) => (e instanceof ApiError ? e.message : t.errors.generic);

export function Assistance() {
  const q = useQuery({ queryKey: KEY, queryFn: () => api<Data>("/admin/assistance"), refetchInterval: 60_000 });
  const [params] = useSearchParams();
  const asked = params.get("demande"); // « Lire la réponse », en haut d'un autre écran
  const [opened, setOpened] = useState(asked);
  useEffect(() => void (asked && setOpened(asked)), [asked]);
  if (q.error instanceof ApiError && q.error.code === "assistance.off") return <p className="alert alert-info">{a.off}</p>;
  if (q.isError) return <LoadError onRetry={() => void q.refetch()} />;
  const d = q.data;
  if (!d) return <section className="card aid-loading" aria-hidden />;
  return (
    <div className="aid">
      <AskForm data={d} onSent={setOpened} />
      {d.demandes.length > 0 && <Asks asks={d.demandes} opened={opened} />}
      <Share data={d} />
    </div>
  );
}

/* ——— Écrire ——— */

const FIELD: Record<string, "message" | "courriel" | "telephone"> = { "assistance.message": "message", "assistance.courriel": "courriel", "assistance.telephone": "telephone" };

function AskForm({ data, onSent }: { data: Data; onSent: (number: string) => void }) {
  const qc = useQueryClient();
  const id = useId();
  const form = useRef<HTMLFormElement>(null);
  const [notice, setNotice] = useState<{ tone: "ok" | "error"; text: string; field?: string } | null>(null);
  const send = useMutation({
    mutationFn: (body: Record<string, string>) => post<{ numero: string }>("/admin/assistance/demandes", body),
    onSuccess: async (r) => {
      (form.current?.elements.namedItem("message") as HTMLTextAreaElement).value = "";
      await qc.invalidateQueries({ queryKey: KEY });
      setNotice({ tone: "ok", text: a.sent(r.numero) });
      onSent(r.numero);
    },
    onError: (e: Error) => {
      const field = e instanceof ApiError ? FIELD[e.code] : undefined;
      setNotice({ tone: "error", text: said(e), field });
      if (field) (form.current?.elements.namedItem(field) as HTMLElement | null)?.focus();
    },
  });
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setNotice(null);
    send.mutate(Object.fromEntries(new FormData(e.currentTarget)) as Record<string, string>);
  }
  const wrong = (field: string) => (notice?.field === field ? { "aria-invalid": true, "aria-describedby": `${id}-notice` } : {});
  return (
    <section id="reglage-ecrire-equipe" className="card card-pad aid-card" aria-labelledby={`${id}-title`}>
      <header>
        <h2 id={`${id}-title`}>{a.askTitle}</h2>
        <p className="muted">{a.askIntro}</p>
      </header>
      <form ref={form} className="aid-form" onSubmit={submit}>
        <label className="field">
          <span>{a.subject}</span>
          <select className="input" name="sujet" defaultValue="documents">
            {Object.entries(a.subjects).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <label className="field aid-wide">
          <span>{a.message}</span>
          <textarea className="input" name="message" rows={5} maxLength={3000} required {...wrong("message")} />
          <span className="small muted">{a.messageHint}</span>
        </label>
        <label className="field">
          <span>{a.email}</span>
          <input className="input" name="courriel" type="email" autoComplete="email" maxLength={200} defaultValue={data.contact.courriel} {...wrong("courriel")} />
        </label>
        <label className="field">
          <span>{a.whatsapp}</span>
          <input className="input" name="telephone" type="tel" autoComplete="tel" maxLength={40} placeholder="+229 01 00 00 00 00" {...wrong("telephone")} />
        </label>
        <input type="hidden" name="nom" value={data.contact.nom} />
        {notice && (
          <p id={`${id}-notice`} className={`alert alert-${notice.tone} aid-wide`} role={notice.tone === "error" ? "alert" : "status"}>
            {notice.text}
          </p>
        )}
        <div className="aid-send aid-wide">
          <button type="submit" className="btn btn-primary" disabled={send.isPending}>
            <IconMail /> {send.isPending ? a.sending : a.send}
          </button>
          {!data.accord && (
            <a className="small" href="#reglage-partage-etat">
              {a.faster}
            </a>
          )}
        </div>
      </form>
    </section>
  );
}

function Asks({ asks, opened }: { asks: Data["demandes"]; opened: string | null }) {
  const id = useId();
  return (
    <section className="card card-pad aid-card" aria-labelledby={`${id}-asks`}>
      <h2 id={`${id}-asks`}>{a.asks}</h2>
      <ul className="aid-asks">
        {asks.map((x) => (
          <AskLine key={x.numero} ask={x} start={x.numero === opened} />
        ))}
      </ul>
    </section>
  );
}

const TONE = { recue: "badge-accent", en_cours: "badge-accent", repondue: "badge-ok", close: "" } as const;

function AskLine({ ask, start }: { ask: Data["demandes"][number]; start: boolean }) {
  const qc = useQueryClient();
  const id = useId();
  const [open, setOpen] = useState(start);
  const [notice, setNotice] = useState<Parameters<Say>[0]>(null);
  const [text, setText] = useState("");
  const [lacking, setLacking] = useState(false);
  useEffect(() => void (start && setOpen(true)), [start]);
  const path = `/admin/assistance/demandes/${ask.numero}`;
  const key = [...KEY, ask.numero];
  const thread = useQuery({ queryKey: key, queryFn: () => api<Thread>(path), enabled: open, refetchInterval: 60_000 });
  const step = useMutation({
    mutationFn: (body: { geste: string; texte?: string; satisfait?: boolean }) => post<Thread>(path, body),
    onSuccess: (d) => {
      setNotice(null);
      setText("");
      setLacking(false);
      if (d.efface) void qc.invalidateQueries({ queryKey: KEY });
      else qc.setQueryData(key, d);
    },
    onError: (e: Error) => setNotice({ tone: "error", text: said(e) }),
  });
  const d = thread.data;
  // Ouvrir la demande, c'est lire la réponse : elle ne s'annonce plus.
  const last = d?.echanges?.length;
  useEffect(() => {
    if (!last) return;
    void qc.invalidateQueries({ queryKey: NEWS });
    void qc.invalidateQueries({ queryKey: KEY, exact: true });
  }, [last, qc]);
  const etat = d?.etat ?? ask.etat;
  const gone = d?.efface || (thread.error instanceof ApiError && thread.error.status === 404);
  const answered = d?.etat === "repondue" && !d.avis;
  return (
    <li className="aid-ask">
      <button type="button" className="aid-ask-head" aria-expanded={open} aria-controls={id} onClick={() => setOpen(!open)}>
        <span className="aid-ask-what">
          <strong>{a.subjects[ask.sujet]}</strong>
          <span className="small muted">
            {ask.numero}, {ago(ask.cree)}
          </span>
        </span>
        {etat && <span className={`badge ${TONE[etat]}`}>{!d && ask.nouvelle ? a.fresh : a.states[etat]}</span>}
        <IconChevron />
      </button>
      {open && (
        <div id={id} className="aid-thread">
          {gone && <p className="small muted">{a.erased}</p>}
          {!gone && thread.isError && <p className="alert alert-error small">{said(thread.error)}</p>}
          {d?.echanges?.map((x, i) => (
            <article key={i} className={`aid-said is-${x.de}`}>
              <p className="small muted">
                {x.de === "equipe" ? a.team : a.you}, {ago(x.le)}
              </p>
              <p>{x.texte}</p>
            </article>
          ))}
          {notice && (
            <p className={`alert alert-${notice.tone} small`} role="alert">
              {notice.text}
            </p>
          )}
          {answered && !lacking && (
            <div className="aid-enough" role="group" aria-label={a.enough}>
              <span>{a.enough}</span>
              <button type="button" className="btn small" disabled={step.isPending} onClick={() => step.mutate({ geste: "avis", satisfait: true })}>
                <IconCheck /> {a.yes}
              </button>
              <button type="button" className="btn btn-ghost small" disabled={step.isPending} onClick={() => setLacking(true)}>
                {a.notYet}
              </button>
            </div>
          )}
          {d?.echanges && (!answered || lacking) && (
            <form
              className="aid-more"
              onSubmit={(e) => {
                e.preventDefault();
                if (text.trim()) step.mutate(lacking ? { geste: "avis", satisfait: false, texte: text } : { geste: "ajouter", texte: text });
              }}
            >
              <label className="field">
                <span>{lacking ? a.notYetHint : a.more}</span>
                <textarea className="input" rows={2} maxLength={3000} value={text} onChange={(e) => setText(e.target.value)} />
              </label>
              <button type="submit" className="btn small" disabled={!text.trim() || step.isPending}>
                {a.add}
              </button>
            </form>
          )}
          {d?.echanges && (
            <button type="button" className="btn btn-ghost small aid-erase" disabled={step.isPending} onClick={() => window.confirm(a.eraseConfirm) && step.mutate({ geste: "effacer" })}>
              <IconTrash /> {a.erase}
            </button>
          )}
        </div>
      )}
    </li>
  );
}

/* ——— Partager l'état ——— */

function Share({ data: d }: { data: Data }) {
  const qc = useQueryClient();
  const id = useId();
  const [client, setClient] = useState(d.client);
  const [name, setName] = useState(d.poste);
  const [notice, setNotice] = useState<Parameters<Say>[0]>(null);
  const done = (x: Data) => {
    qc.setQueryData(KEY, x);
    qc.setQueryData<News>(NEWS, (old) => ({ reponses: old?.reponses ?? [], message: x.message }));
    setClient(x.client);
    setName(x.poste);
  };
  const choose = useMutation({
    mutationFn: (accord: boolean) => put<Data>("/admin/assistance", { accord, client, poste: name }),
    onSuccess: (x) => {
      done(x);
      setNotice(x.accord ? null : { tone: "ok", text: x.a_retirer ? a.stopping : a.stopped });
    },
    onError: (e: Error) => setNotice({ tone: "error", text: said(e) }),
  });
  const now = useMutation({ mutationFn: () => post<Data>("/admin/assistance/envoyer"), onSuccess: done, onError: (e: Error) => setNotice({ tone: "error", text: said(e) }) });
  const busy = choose.isPending || now.isPending;
  // La fiche montrée porte les noms en cours de saisie : ce sont eux qui partiront.
  const shown = { ...d.apercu, client: client.trim(), poste: { ...d.apercu.poste, nom: name.trim() } };
  const renamed = client.trim() !== d.client || name.trim() !== d.poste;
  return (
    <section id="reglage-partage-etat" className="card card-pad aid-card" aria-labelledby={`${id}-title`}>
      <header>
        <h2 id={`${id}-title`}>{a.shareTitle}</h2>
        <p className="muted">{a.shareIntro}</p>
      </header>
      {d.accord && (
        <p className={`aid-state ${d.cause ? "is-late" : ""}`} role="status">
          {d.cause ? <IconAlert /> : <IconShield />}
          <span>{d.cause ? a.failed(d.cause) : d.envoye ? a.on(ago(d.envoye)) : a.waiting}</span>
        </p>
      )}
      {!d.accord && d.a_retirer && !notice && <p className="alert alert-warn small">{a.stopping}</p>}
      {notice && (
        <p className={`alert alert-${notice.tone} small`} role="status">
          {notice.text}
        </p>
      )}
      <div className="aid-sheet">
        <div className="aid-sheet-head">
          <h3>{a.what}</h3>
          <button type="button" className="btn btn-ghost small" onClick={() => void copyText(sheetText(shown)).then((ok) => ok && setNotice({ tone: "ok", text: a.copied }))}>
            <IconCopy /> {a.copy}
          </button>
        </div>
        <dl>
          {sheet(shown).map((b) => (
            <div key={b.title}>
              <dt>{b.title}</dt>
              {b.lines.map((l, i) => (
                <dd key={i} className={l.tone && `is-${l.tone}`}>
                  {l.text}
                </dd>
              ))}
            </div>
          ))}
        </dl>
        <details>
          <summary>{a.exact}</summary>
          <pre tabIndex={0}>{JSON.stringify(shown, null, 2)}</pre>
        </details>
      </div>
      <div className="aid-columns">
        <div className="aid-never">
          <h3>
            <IconLock /> {a.never}
          </h3>
          <ul>
            {a.neverList.map((x) => (
              <li key={x}>{x}</li>
            ))}
          </ul>
        </div>
        <div className="aid-names">
          <label className="field">
            <span>{a.client}</span>
            <input className="input" value={client} maxLength={120} onChange={(e) => setClient(e.target.value)} />
            <span className="small muted">{a.clientHint}</span>
          </label>
          <label className="field">
            <span>{d.apercu.poste.forme === "windows" ? a.post : a.server}</span>
            <input className="input" value={name} maxLength={60} placeholder={a.postExample} onChange={(e) => setName(e.target.value)} />
          </label>
        </div>
      </div>
      <p className="small muted">{a.rules}</p>
      <div className="aid-actions">
        {!d.accord && (
          <button type="button" className="btn btn-primary" disabled={busy} onClick={() => choose.mutate(true)}>
            {choose.isPending ? a.accepting : a.accept}
          </button>
        )}
        {d.accord && renamed && (
          <button type="button" className="btn btn-primary" disabled={busy} onClick={() => choose.mutate(true)}>
            {a.rename}
          </button>
        )}
        {d.accord && !renamed && (
          <button type="button" className="btn" disabled={busy} onClick={() => now.mutate()}>
            {now.isPending ? a.accepting : a.refresh}
          </button>
        )}
        {d.accord && (
          <button type="button" className="btn btn-ghost" disabled={busy} onClick={() => window.confirm(a.stopConfirm) && choose.mutate(false)}>
            {a.stop}
          </button>
        )}
      </div>
    </section>
  );
}

/* ——— Le mot de l'équipe, en haut de chaque écran de l'administrateur ——— */

export function TeamNote() {
  const { me, can } = useAuth();
  const qc = useQueryClient();
  const at = useLocation();
  const q = useQuery({
    queryKey: NEWS,
    queryFn: () => api<News>("/admin/assistance/message"),
    enabled: !!me && can(...ORG_ADMIN),
    staleTime: 5 * 60_000,
    refetchInterval: 10 * 60_000,
    retry: false,
  });
  const read = useMutation({
    mutationFn: () => post("/admin/assistance/lu"),
    onMutate: () => qc.setQueryData<News>(NEWS, (old) => ({ reponses: old?.reponses ?? [], message: null })),
    onSettled: () => void qc.invalidateQueries({ queryKey: KEY }),
  });
  const m = q.data?.message;
  const answers = q.data?.reponses ?? [];
  if (!m && !answers.length) return null;
  const here = at.pathname === "/administration" && new URLSearchParams(at.search).get("onglet") === "assistance";
  const TAB = "/administration?onglet=assistance&reglage=ecrire-equipe";
  return (
    <aside className="team-note" aria-label={a.note}>
      {answers.map((x) => (
        <p key={x.numero} className="team-note-answer">
          <span>{a.answered(a.subjects[x.sujet])}</span>
          <Link className="btn small" to={`/administration?onglet=assistance&demande=${x.numero}`}>
            {a.readAnswer}
          </Link>
        </p>
      ))}
      {m && (
        <>
          <p className="team-note-who">
            <strong>{a.note}</strong>
            <span className="small muted">{ago(m.le)}</span>
          </p>
          <p className="team-note-text">{m.texte}</p>
          <div className="team-note-actions">
            <button type="button" className="btn small" onClick={() => read.mutate()}>
              <IconCheck /> {a.noteRead}
            </button>
            {!here && (
              <Link className="btn btn-ghost small" to={TAB} onClick={() => read.mutate()}>
                {a.noteReply}
              </Link>
            )}
          </div>
        </>
      )}
    </aside>
  );
}
