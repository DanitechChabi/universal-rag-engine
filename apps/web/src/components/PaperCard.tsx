// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Relevé d'un papier (ADR-0090) : signes d'arnaque, dates à ne pas rater, sommes. Établi par le serveur sans IA ;
// chaque élément montre la phrase exacte du papier. Un rappel est une tâche ordinaire.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router";
import { API, api, post } from "../api";
import { useAuth } from "../auth";
import { t } from "../i18n";
import { agendaHref, calendarLeaf, countdown, deadlinesQuery, paperQuery, upcoming, type Deadline } from "../papers";
import { IconAlert, IconCalendar, IconCheck, IconFile, IconShield } from "./icons";

const p = t.papers;

/** Une échéance : la feuille de calendrier, ce qu'il y a à faire, la phrase du papier, et les gestes utiles. */
function DeadlineRow({ deadline: d, documentId, title, showTitle, doubtful }: { deadline: Deadline; documentId: string; title: string; showTitle?: boolean; doubtful?: boolean }) {
  const { me } = useAuth();
  const qc = useQueryClient();
  const [failed, setFailed] = useState(false);
  const refresh = () => {
    setFailed(false);
    void qc.invalidateQueries({ queryKey: ["paper", documentId] });
    void qc.invalidateQueries({ queryKey: deadlinesQuery.queryKey });
    void qc.invalidateQueries({ queryKey: ["tasks"] });
  };
  const remind = useMutation({
    mutationFn: async (done: boolean) => {
      const id =
        d.rappel?.id ??
        (
          await post<{ id: string }>("/tasks", {
            title: `${p.kinds[d.genre]} : ${title}`.slice(0, 200),
            description: d.phrase,
            due_date: d.date,
            assignee_id: me!.user_id,
            document_id: documentId,
            origin: "suggestion",
            priority: (d.jours_restants ?? 99) <= 7 ? "haute" : "normale",
          })
        ).id;
      if (done) await api(`/tasks/${id}/status`, { method: "POST", body: JSON.stringify({ status: "terminee" }) });
    },
    onSuccess: refresh,
    onError: () => setFailed(true),
  });
  const when = countdown(d);
  const leaf = d.date ? calendarLeaf(d.date) : null;
  return (
    <li className={`deadline tone-${when.tone}`}>
      <span className="deadline-leaf" title={leaf?.full} aria-label={leaf?.full}>
        {leaf ? (
          <>
            <b>{leaf.day}</b>
            <span>{leaf.month}</span>
          </>
        ) : (
          <IconCalendar />
        )}
      </span>
      <div className="deadline-body">
        <p className="deadline-head">
          <strong>{p.kinds[d.genre]}</strong>
          <span className="deadline-count">{when.text}</span>
        </p>
        {showTitle && (
          <a className="deadline-doc" href={`${API}/documents/${documentId}/open`} target="_blank" rel="noopener noreferrer">
            <IconFile /> {title}
          </a>
        )}
        <blockquote>{d.phrase}</blockquote>
        {doubtful && (
          <p className="small deadline-doubt">
            <IconAlert /> {p.doubtful}
          </p>
        )}
        {d.estimee && <p className="small muted">{p.estimated}</p>}
        {d.date && !d.rappel?.regle && (
          <div className="deadline-actions">
            {d.rappel ? (
              <Link className="deadline-set" to="/taches">
                <IconCheck /> {p.reminderSet}
              </Link>
            ) : (
              (d.jours_restants ?? 0) >= 0 &&
              !doubtful && (
                <button type="button" className="btn btn-primary small" disabled={remind.isPending} onClick={() => remind.mutate(false)}>
                  {p.remind}
                </button>
              )
            )}
            <button type="button" className="btn btn-ghost small" disabled={remind.isPending} onClick={() => remind.mutate(true)}>
              {p.settled}
            </button>
            {(d.jours_restants ?? 0) >= 0 && !doubtful && (
              <a className="btn btn-ghost small" href={agendaHref(API, documentId, d.date)} download>
                <IconCalendar /> {p.calendar}
              </a>
            )}
          </div>
        )}
        {failed && (
          <p className="small deadline-failed" role="alert">
            {t.assistant.actionFailed}
          </p>
        )}
      </div>
    </li>
  );
}

/** Signes d'arnaque, montrés avant l'explication : c'est la première chose à savoir. */
export function PaperAlert({ documentId }: { documentId: string }) {
  const paper = useQuery(paperQuery(documentId)).data;
  if (!paper || paper.vigilance.niveau === "rien") return null;
  const { niveau, signes } = paper.vigilance;
  return (
    <section className={`paper-alert paper-alert-${niveau}`} role="note" aria-label={p.alertTitle[niveau]}>
      <h3>
        <IconAlert /> {p.alertTitle[niveau]}
      </h3>
      <ul>
        {signes.map((s) => (
          <li key={s.code}>
            <strong>{p.signs[s.code]?.title ?? p.otherSign}</strong>
            <q>{s.phrase}</q>
            {p.signs[s.code] && <span>{p.signs[s.code]!.advice}</span>}
          </li>
        ))}
      </ul>
      <p className="small">{p.alertFoot}</p>
    </section>
  );
}

export function PaperCard({ documentId }: { documentId: string }) {
  const q = useQuery(paperQuery(documentId));
  if (!q.data) return null; // relevé indisponible (document retiré, réseau) : l'explication suffit
  const paper = q.data;
  if (!paper.lisible)
    return (
      <div className="alert alert-warn small" role="note">
        {p.unreadable}
      </div>
    );
  return (
    <section className="paper-card" aria-label={p.title(paper.title)}>
      {paper.echeances.length > 0 && (
        <>
          <h3 className="paper-h">{p.deadlines(paper.echeances.length)}</h3>
          <ul className="deadlines">
            {paper.echeances.map((d) => (
              <DeadlineRow key={`${d.date}-${d.phrase}`} deadline={d} documentId={documentId} title={paper.title} doubtful={paper.vigilance.niveau === "attention"} />
            ))}
          </ul>
        </>
      )}
      {paper.sommes.length > 0 && (
        <>
          <h3 className="paper-h">{p.amounts}</h3>
          <ul className="paper-amounts">
            {paper.sommes.map((s) => (
              <li key={s.texte}>
                <b>{s.texte}</b>
                <q>{s.phrase}</q>
              </li>
            ))}
          </ul>
        </>
      )}
      {paper.vigilance.niveau === "rien" && (
        <p className="paper-calm">
          <IconShield /> {p.calm}
        </p>
      )}
      <p className="small muted paper-foot">{p.foot}</p>
    </section>
  );
}

/** « À ne pas rater » : les prochaines échéances de mes papiers (accueil et « Mes documents »). */
export function UpcomingDeadlines({ limit = 3 }: { limit?: number }) {
  const q = useQuery({ ...deadlinesQuery, retry: false });
  const items = upcoming(q.data?.items ?? [], limit);
  if (!items.length) return null;
  return (
    <section className="paper-card upcoming" aria-label={p.upcoming}>
      <h2 className="paper-h">
        <IconCalendar /> {p.upcoming}
      </h2>
      <ul className="deadlines">
        {items.map((d) => (
          <DeadlineRow key={`${d.document_id}-${d.date}-${d.phrase}`} deadline={d} documentId={d.document_id} title={d.title} showTitle doubtful={d.douteux} />
        ))}
      </ul>
    </section>
  );
}
