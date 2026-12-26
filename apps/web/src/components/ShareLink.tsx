// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Partage d'un site par un lien (ADR-0101). Avant l'envoi, on voit ce que le lien donne à lire ; après, le même lien
// suit les corrections du site, se prolonge ou s'arrête. La page part chiffrée : la clé n'est que dans le lien.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { Link } from "react-router";
import { api, ApiError, del, post } from "../api";
import { ORG_ADMIN, useAuth } from "../auth";
import { t } from "../i18n";
import { copyText } from "../markdown";
import { canShare, shareText } from "../pwa";
import { IconCheck, IconCopy, IconFile, IconLock, IconMail, IconOpen, IconRefresh, IconShare } from "./icons";
import { Panel, usePanelClose } from "./Panel";
import { LoadError } from "./ui";

const p = t.partage;

export type SharedLink = {
  id: string;
  titre: string;
  etat: "ouvert" | "arret" | "arrete" | "fini";
  raison: string | null;
  cree: string;
  maj: string;
  fin: string;
  documents: number;
  /** Absent d'un lien fermé, et de la vue de l'administrateur : le lien donne la page à lire. */
  url?: string | null;
  modifies?: string[];
  conversation?: string | null;
  message?: string | null;
  change?: boolean;
  auteur?: string;
};
export type Prepared = {
  permis: boolean;
  motif: string | null;
  titre: string;
  documents: { titre: string; informations: number }[];
  a_completer: string[];
  a_verifier: number;
  durees: number[];
  lien: SharedLink | null;
};

const DAY = 86_400_000;
export const longDate = (iso: string) => new Date(iso).toLocaleDateString("fr-FR", { day: "numeric", month: "long", year: "numeric" });

/** Durée accordée plus courte que la durée demandée (essai : 30 jours au plus). */
export const shortened = (asked: number, fin: string, now = Date.now()) => new Date(fin).getTime() - now < (asked - 1) * DAY;

function useLinks() {
  const qc = useQueryClient();
  return () => {
    void qc.invalidateQueries({ queryKey: ["partage"] });
    void qc.invalidateQueries({ queryKey: ["partages"] });
    void qc.invalidateQueries({ queryKey: ["partage-admin"] });
  };
}

/** Bouton « Copier » qui dit que c'est fait, puis redevient lui-même. */
function CopyButton({ text, primary }: { text: string; primary?: boolean }) {
  const [copied, setCopied] = useState(false);
  const timer = useRef<number | undefined>(undefined);
  useEffect(() => () => window.clearTimeout(timer.current), []);
  return (
    <button
      type="button"
      className={`btn small ${primary ? "btn-primary" : "btn-ghost"}`}
      onClick={() =>
        void copyText(text).then((ok) => {
          setCopied(ok);
          window.clearTimeout(timer.current);
          if (ok) timer.current = window.setTimeout(() => setCopied(false), 2000);
        })
      }
    >
      {copied ? <IconCheck /> : <IconCopy />} <span aria-live="polite">{copied ? p.copied : p.copy}</span>
    </button>
  );
}

/** Envoyer le lien : feuille de partage du téléphone, courriel partout. */
function SendButtons({ link }: { link: SharedLink & { url: string } }) {
  return (
    <>
      {canShare() && (
        <button type="button" className="btn btn-ghost small" onClick={() => void shareText(link.titre, `${link.titre}\n${link.url}`)}>
          <IconShare /> {p.send}
        </button>
      )}
      <a className="btn btn-ghost small" href={`mailto:?subject=${encodeURIComponent(link.titre)}&body=${encodeURIComponent(p.mail(link.titre, link.url))}`}>
        <IconMail /> {p.email}
      </a>
    </>
  );
}

function useStop(onDone: (text: string) => void) {
  const refresh = useLinks();
  return useMutation({
    mutationFn: (link: SharedLink) => del<{ arrete: boolean }>(`/partages/${link.id}`),
    onSuccess: (r) => {
      onDone(r.arrete ? p.stopped : p.stopLater);
      refresh();
    },
    onError: (e: Error) => onDone(e.message),
  });
}

function useExtend(onDone: (text: string) => void) {
  const refresh = useLinks();
  return useMutation({
    mutationFn: ({ id, jours }: { id: string; jours: number }) => api<SharedLink>(`/partages/${id}`, { method: "PATCH", body: JSON.stringify({ jours }) }),
    onSuccess: (link, { jours }) => {
      onDone(`${p.until(longDate(link.fin))}${shortened(jours, link.fin) ? ` ${p.trialLimit}` : ""}`);
      refresh();
    },
    onError: (e: Error) => onDone(e.message),
  });
}

function Durations({ days, value, onChange }: { days: number[]; value: number; onChange: (d: number) => void }) {
  return (
    <fieldset className="segmented-field">
      <legend>{p.duration}</legend>
      <div className="segmented" role="radiogroup" aria-label={p.duration}>
        {days.map((d) => (
          <label key={d} className={value === d ? "is-on" : undefined}>
            <input type="radio" name="partage-duree" value={d} checked={value === d} onChange={() => onChange(d)} />
            <span>{p.days[d] ?? `${d} jours`}</span>
          </label>
        ))}
      </div>
    </fieldset>
  );
}

/** Ce que le lien donne à lire : chaque document et le nombre d'informations de la page qui en viennent. */
export function Reveals({ data }: { data: Pick<Prepared, "documents" | "a_completer" | "a_verifier"> }) {
  return (
    <section className="share-reveals" aria-label={p.reveals}>
      <h3>{p.reveals}</h3>
      {data.documents.length === 0 ? (
        <p className="small muted">{p.noDocument}</p>
      ) : (
        <>
          <ul>
            {data.documents.map((d) => (
              <li key={d.titre}>
                <IconFile />
                <span className="share-doc">{d.titre}</span>
                <span className="muted">{p.informations(d.informations)}</span>
              </li>
            ))}
          </ul>
          <p className="small muted">{p.revealsHint}</p>
        </>
      )}
      {data.a_completer.length > 0 && <p className="alert alert-warn small">{p.blanks(data.a_completer)}</p>}
      {data.a_verifier > 0 && <p className="alert alert-warn small">{p.unsure(data.a_verifier)}</p>}
    </section>
  );
}

/** Pourquoi cette personne ne peut pas partager, et ce qu'elle peut faire. */
function Refused({ why }: { why: string | null }) {
  const { can } = useAuth();
  return (
    <div className="alert alert-info small" role="note">
      <IconLock />
      <span>
        {p.refused[why ?? "eteint"] ?? p.refused.eteint}
        {can(...ORG_ADMIN) && why === "personne" && (
          <>
            {" "}
            <Link to="/administration?onglet=parametres&reglage=partage">{p.openSettings}</Link>
          </>
        )}
      </span>
    </div>
  );
}

export function ShareLink({ conversationId, messageId, colors = "", onClose }: { conversationId: string; messageId: string; colors?: string; onClose: () => void }) {
  const { closing, requestClose } = usePanelClose(onClose);
  const refresh = useLinks();
  const [days, setDays] = useState(30);
  const [another, setAnother] = useState(false);
  const [notice, setNotice] = useState<{ tone: "ok" | "error"; text: string } | null>(null);
  const path = `/conversations/${conversationId}/messages/${messageId}/partage`;
  const query = useQuery({
    queryKey: ["partage", conversationId, messageId, colors],
    queryFn: () => api<Prepared>(`${path}${colors ? `?couleurs=${encodeURIComponent(colors)}` : ""}`),
    staleTime: 0,
    gcTime: 0,
    retry: false,
  });
  const say = (text: string) => setNotice({ tone: "ok", text });
  const send = useMutation({
    mutationFn: (body: { jours?: number; lien?: string }) => post<SharedLink>(path, { ...body, couleurs: colors || null }),
    onSuccess: (link, body) => {
      setAnother(false);
      if (body.lien) say(p.updated);
      else if (body.jours && shortened(body.jours, link.fin)) say(p.trialLimit);
      else setNotice(null);
      if (link.url && !body.lien) void copyText(link.url).then((ok) => ok && say(body.jours && shortened(body.jours, link.fin) ? `${p.createdCopied} ${p.trialLimit}` : p.createdCopied));
      refresh();
    },
    onError: (e: Error) => setNotice({ tone: "error", text: e.message }),
  });
  const stop = useStop(say);
  const extend = useExtend(say);
  const data = query.data;
  const link = data?.lien && data.lien.url && !another ? (data.lien as SharedLink & { url: string }) : null;
  const busy = send.isPending || stop.isPending || extend.isPending;
  const error = query.error instanceof ApiError ? query.error.message : query.error ? p.failed : null;

  return (
    <Panel
      label={p.title}
      className="share-panel"
      icon={
        <span className="panel-kind">
          <IconShare />
        </span>
      }
      title={p.title}
      subtitle={data?.titre}
      closing={closing}
      onRequestClose={() => requestClose(true)}
      foot={
        data?.permis && !link ? (
          <div className="agent-editor-actions">
            <button type="button" className="btn btn-primary" disabled={busy} onClick={() => send.mutate({ jours: days })}>
              {send.isPending ? p.creating : p.create}
            </button>
            {another && (
              <button type="button" className="btn btn-ghost" onClick={() => setAnother(false)}>
                {p.back}
              </button>
            )}
          </div>
        ) : undefined
      }
    >
      {query.isPending && (
        <p className="muted" role="status">
          {p.loading}
        </p>
      )}
      {error && (
        <div className="alert alert-warn small" role="alert">
          {error}
        </div>
      )}
      {notice && (
        <div className={`alert alert-${notice.tone} small`} role="status">
          {notice.text}
        </div>
      )}
      {data && !data.permis && <Refused why={data.motif} />}
      {data?.permis && link && (
        <>
          {link.change && (
            <div className="share-change">
              <p>
                <strong>{p.changed}</strong> {p.changedHint}
              </p>
              <button type="button" className="btn btn-primary small" disabled={busy} onClick={() => send.mutate({ lien: link.id })}>
                <IconRefresh /> {send.isPending ? p.updating : p.update}
              </button>
            </div>
          )}
          <div className="share-url">
            <label htmlFor="partage-url">{p.link}</label>
            <input id="partage-url" className="input" readOnly value={link.url} onFocus={(e) => e.currentTarget.select()} />
            <div className="agent-editor-actions">
              <CopyButton text={link.url} primary={!link.change} />
              <SendButtons link={link} />
              <a className="btn btn-ghost small" href={link.url} target="_blank" rel="noopener noreferrer">
                <IconOpen /> {p.see}
              </a>
            </div>
          </div>
          <p className="small muted">{p.privacy}</p>
          {link.modifies && link.modifies.length > 0 && <p className="alert alert-warn small">{p.sourceChanged(link.modifies)}</p>}
          <Until link={link} days={data.durees} busy={busy} onExtend={(jours) => extend.mutate({ id: link.id, jours })} onStop={() => window.confirm(p.confirmStop(link.titre)) && stop.mutate(link)} />
          {link.change && <Reveals data={data} />}
          <button type="button" className="btn btn-ghost small share-another" onClick={() => setAnother(true)}>
            {p.another}
          </button>
        </>
      )}
      {data?.permis && !link && (
        <>
          <Reveals data={data} />
          <Durations days={data.durees} value={days} onChange={setDays} />
          <p className="small muted share-privacy">
            <IconLock /> <span>{p.privacy}</span>
          </p>
        </>
      )}
    </Panel>
  );
}

/** Date de fin, prolongation et arrêt d'un lien ouvert. */
function Until({ link, days, busy, onExtend, onStop }: { link: SharedLink; days: number[]; busy: boolean; onExtend: (d: number) => void; onStop: () => void }) {
  return (
    <div className="share-until">
      <span>{p.until(longDate(link.fin))}</span>
      <select className="input" aria-label={p.extendLabel(link.titre)} value="" disabled={busy} onChange={(e) => e.target.value && onExtend(Number(e.target.value))}>
        <option value="">{p.extend}</option>
        {days.map((d) => (
          <option key={d} value={d}>
            {p.fromToday(p.days[d] ?? `${d} jours`)}
          </option>
        ))}
      </select>
      <button type="button" className="btn btn-ghost small danger" disabled={busy} onClick={onStop}>
        {p.stop}
      </button>
    </div>
  );
}

// ---------------------------------------------------------------- Paramètres : mes liens

export function SharedLinks() {
  const query = useQuery({ queryKey: ["partages"], queryFn: () => api<{ permis: boolean; motif: string | null; liens: SharedLink[] }>("/partages") });
  const [notice, setNotice] = useState<string | null>(null);
  const stop = useStop(setNotice);
  const extend = useExtend(setNotice);
  if (!query.data) return query.isError ? <LoadError onRetry={() => void query.refetch()} /> : <div className="settings-skeleton" aria-hidden />;
  const open = query.data.liens.filter((l) => l.etat === "ouvert");
  const closed = query.data.liens.filter((l) => l.etat !== "ouvert");
  const busy = stop.isPending || extend.isPending;
  return (
    <section className="settings-card" id="reglage-liens-partages" aria-label={p.mine}>
      <header className="settings-card-head">
        <h2>{p.mine}</h2>
        <p className="small muted">{p.mineIntro}</p>
      </header>
      {notice && (
        <div className="alert alert-ok small" role="status">
          {notice}
        </div>
      )}
      {!query.data.permis && <Refused why={query.data.motif} />}
      {query.data.liens.length === 0 && query.data.permis && <p className="muted">{p.none}</p>}
      {open.length > 0 && (
        <ul className="share-list">
          {open.map((l) => (
            <li key={l.id}>
              <div className="share-list-head">
                <span className="share-doc">
                  <strong>{l.titre}</strong> <span className="small muted">{p.created(longDate(l.cree))}</span>
                </span>
                {l.conversation && (
                  <Link className="small" to={`/?c=${l.conversation}`}>
                    {p.conversation}
                  </Link>
                )}
              </div>
              {l.modifies && l.modifies.length > 0 && <p className="alert alert-warn small">{p.sourceChanged(l.modifies)}</p>}
              {l.url ? (
                <div className="agent-editor-actions">
                  <CopyButton text={l.url} />
                  <SendButtons link={l as SharedLink & { url: string }} />
                  <a className="btn btn-ghost small" href={l.url} target="_blank" rel="noopener noreferrer">
                    <IconOpen /> {p.see}
                  </a>
                </div>
              ) : (
                <p className="small muted">{p.keyLost}</p>
              )}
              <Until
                link={l}
                days={[7, 30, 90, 365]}
                busy={busy}
                onExtend={(jours) => extend.mutate({ id: l.id, jours })}
                onStop={() => window.confirm(p.confirmStop(l.titre)) && stop.mutate(l)}
              />
            </li>
          ))}
        </ul>
      )}
      {closed.length > 0 && (
        <details className="share-closed">
          <summary>{p.closed(closed.length)}</summary>
          <ul>
            {closed.map((l) => (
              <li key={l.id}>
                <span>{l.titre}</span>
                <span className="small muted">{closedReason(l)}</span>
              </li>
            ))}
          </ul>
        </details>
      )}
    </section>
  );
}

export function closedReason(l: SharedLink): string {
  if (l.etat === "arret") return p.stopLater;
  return p.reasons[l.etat === "fini" ? "fin" : (l.raison ?? "auteur")] ?? p.reasons.auteur;
}

// ---------------------------------------------------------------- Administration

type SharingData = { eteint: boolean; qui: "personne" | "admins" | "tous"; liens: SharedLink[] };

/** Qui peut partager une page hors de l'organisation, et les liens ouverts de chacun. */
export function SharingSettings() {
  const qc = useQueryClient();
  const refresh = useLinks();
  const [notice, setNotice] = useState<{ tone: "ok" | "error"; text: string } | null>(null);
  const query = useQuery({ queryKey: ["partage-admin"], queryFn: () => api<SharingData>("/admin/settings/partage") });
  const save = useMutation({
    mutationFn: (qui: SharingData["qui"]) => api("/admin/settings/partage", { method: "PUT", body: JSON.stringify({ qui }) }),
    onMutate: (qui) => qc.setQueryData<SharingData>(["partage-admin"], (d) => d && { ...d, qui }),
    onSuccess: () => {
      setNotice({ tone: "ok", text: t.admin.recoverySaved });
      window.setTimeout(refresh, 1500); // les liens que la règle ne permet plus s'arrêtent juste après
    },
    onError: (e: Error) => {
      setNotice({ tone: "error", text: e.message });
      refresh();
    },
  });
  const stop = useStop((text) => setNotice({ tone: "ok", text }));
  const d = query.data;
  if (!d) return null;
  return (
    <section id="reglage-partage" className="card card-pad share-admin" aria-label={p.adminTitle}>
      <h2>{p.adminTitle}</h2>
      <p className="small muted">{p.adminIntro}</p>
      {d.eteint && <p className="alert alert-info small">{p.refused.eteint}</p>}
      {notice && (
        <div className={`alert alert-${notice.tone} small`} role="status">
          {notice.text}
        </div>
      )}
      <div className="share-who" role="radiogroup" aria-label={p.who}>
        {(["personne", "admins", "tous"] as const).map((x) => (
          <label key={x} className={d.qui === x ? "is-on" : undefined}>
            <input type="radio" name="partage-qui" value={x} checked={d.qui === x} disabled={save.isPending || d.eteint} onChange={() => save.mutate(x)} />
            <span>
              <strong>{p.whoOptions[x].label}</strong>
              <span className="small muted">{p.whoOptions[x].hint}</span>
            </span>
          </label>
        ))}
      </div>
      <h3>{p.adminOpen(d.liens.length)}</h3>
      {d.liens.length > 0 && (
        <ul className="share-admin-list">
          {d.liens.map((l) => (
            <li key={l.id}>
              <span className="share-doc">
                <strong>{l.titre}</strong>
                <span className="small muted">{p.adminLine(l.auteur ?? "", longDate(l.fin), l.documents)}</span>
              </span>
              <button type="button" className="btn btn-ghost small danger" disabled={stop.isPending} onClick={() => window.confirm(p.confirmStop(l.titre)) && stop.mutate(l)}>
                {p.stop}
              </button>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
