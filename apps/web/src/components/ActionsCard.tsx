// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Actions suggérées sous une réponse (ADR-0062) : l'IA propose, une personne décide. Rien n'est créé
// sans passer par le formulaire prérempli ; les suggestions sont gardées avec la réponse.
import { useMutation, useQuery } from "@tanstack/react-query";
import { useEffect, useState, type CSSProperties } from "react";
import { Link } from "react-router";
import { api, ApiError, post } from "../api";
import { useAuth } from "../auth";
import { t } from "../i18n";
import { TaskEditor, WorkflowEditor } from "../pages/Tasks";
import {
  dueLabel,
  emptyTask,
  PRIORITY_LABEL,
  statusText,
  taskFromSuggestion,
  workflowFromTemplate,
  workflowTemplatesQuery,
  type Suggestion,
  type Suggestions,
  type Task,
  type TaskDraft,
  type WorkflowDraft,
} from "../tasks";
import { IconCalendar, IconCheck, IconFlag, IconPlus, IconRefresh, IconSuggest, IconTasks, IconValidation, IconWorkflow, IconX } from "./icons";

const s = t.actions;

type Editing = { index: number | null; task?: TaskDraft; workflow?: WorkflowDraft };

export function ActionsCard({ messageId, onClose }: { messageId: string; onClose: () => void }) {
  const { me } = useAuth();
  const templates = useQuery(workflowTemplatesQuery);
  const linked = useQuery({
    queryKey: ["tasks", "message", messageId],
    queryFn: () => api<{ items: Task[] }>(`/tasks?message_id=${messageId}`),
  });
  const suggest = useMutation({ mutationFn: () => post<Suggestions>(`/messages/${messageId}/actions`) });
  const [hidden, setHidden] = useState<Set<number>>(new Set());
  const [created, setCreated] = useState<Set<number>>(new Set());
  const [editing, setEditing] = useState<Editing | null>(null);

  useEffect(() => {
    suggest.mutate();
  }, [messageId]); // eslint-disable-line react-hooks/exhaustive-deps

  const result = suggest.data;
  const items = (result?.items ?? []).map((x, i) => ({ x, i })).filter(({ i }) => !hidden.has(i));
  const error = suggest.error instanceof ApiError ? suggest.error.message : suggest.isError ? t.assistant.actionFailed : null;
  const user = me!.user_id;

  function open(x: Suggestion, i: number) {
    if (x.kind === "circuit") {
      const tpl = templates.data?.items.find((tp) => tp.key === x.template) ?? null;
      setEditing({
        index: i,
        workflow: workflowFromTemplate(tpl, user, { title: x.title, description: x.detail, message_id: messageId }),
      });
    } else setEditing({ index: i, task: taskFromSuggestion(x, user, messageId) });
  }

  const context = (
    <p className="suggest-context small">
      <IconSuggest /> {s.context}
    </p>
  );

  return (
    <section className="actions-card" aria-label={s.title}>
      <header className="actions-head">
        <span className="actions-icon" aria-hidden>
          <IconSuggest />
        </span>
        <div>
          <strong>{s.title}</strong>
          <p className="muted small">{s.hint}</p>
        </div>
        <button type="button" className="icon-btn" onClick={onClose} aria-label={s.close} title={s.close}>
          <IconX />
        </button>
      </header>

      {suggest.isPending && (
        <div className="actions-loading" role="status" aria-live="polite">
          <span className="spinner" /> {s.thinking}
          {[0, 1, 2].map((i) => (
            <span key={i} className="actions-skeleton" style={{ "--i": i } as CSSProperties} aria-hidden />
          ))}
        </div>
      )}
      {error && <p className="alert alert-error small">{error}</p>}
      {result && !result.available && (
        <div className="alert alert-info small actions-unavailable">
          {s.unavailable}
          <button type="button" className="btn btn-ghost small" onClick={() => suggest.mutate()}>
            <IconRefresh /> {s.retry}
          </button>
        </div>
      )}
      {result?.available && items.length === 0 && <p className="muted small actions-none">{(result.items.length ? s.allHandled : s.none)}</p>}

      {items.length > 0 && (
        <ul className="suggest-list">
          {items.map(({ x, i }, n) => {
            const due = dueLabel(x.due_date);
            const done = created.has(i);
            return (
              <li key={i} className={`suggest-item is-${x.kind} ${done ? "is-created" : ""}`} style={{ "--i": n } as CSSProperties}>
                <span className="suggest-kind" aria-hidden>
                  {x.kind === "circuit" ? <IconWorkflow /> : x.kind === "validation" ? <IconValidation /> : <IconTasks />}
                </span>
                <div className="suggest-text">
                  <strong>{x.title}</strong>
                  {x.detail && <span className="muted small">{x.detail}</span>}
                  <span className="task-row-meta">
                    <span className="task-chip">{s.kinds[x.kind]}{x.kind === "circuit" && x.template ? ` · ${templates.data?.items.find((tp) => tp.key === x.template)?.name ?? ""}` : ""}</span>
                    {due && (
                      <span className={`task-chip task-due is-${due.tone}`}>
                        <IconCalendar /> {due.text}
                      </span>
                    )}
                    {x.priority === "haute" && (
                      <span className="task-chip task-high">
                        <IconFlag /> {PRIORITY_LABEL.haute}
                      </span>
                    )}
                  </span>
                </div>
                <div className="suggest-actions">
                  {done ? (
                    <span className="suggest-done">
                      <IconCheck /> {s.created}
                    </span>
                  ) : (
                    <>
                      <button type="button" className="btn small" onClick={() => open(x, i)}>
                        {s.review}
                      </button>
                      <button type="button" className="icon-btn" onClick={() => setHidden((h) => new Set(h).add(i))} aria-label={s.ignore} title={s.ignore}>
                        <IconX />
                      </button>
                    </>
                  )}
                </div>
              </li>
            );
          })}
        </ul>
      )}

      <footer className="actions-foot">
        <button type="button" className="btn btn-ghost small" onClick={() => setEditing({ index: null, task: emptyTask(user, { message_id: messageId }) })}>
          <IconPlus /> {s.manualTask}
        </button>
        <button type="button" className="btn btn-ghost small" onClick={() => setEditing({ index: null, workflow: workflowFromTemplate(null, user, { message_id: messageId }) })}>
          <IconWorkflow /> {s.manualWorkflow}
        </button>
      </footer>

      {(linked.data?.items.length ?? 0) > 0 && (
        <div className="actions-linked">
          <span className="muted small">{s.linked}</span>
          {linked.data!.items.map((task) =>
            task.workflow ? (
              <Link key={task.id} to={`/taches?vue=circuits&c=${task.workflow.id}`} className="linked-chip">
                <IconWorkflow />
                <span>{task.workflow.title}</span>
                <em>{s.workflowState(task.workflow.status)}</em>
              </Link>
            ) : (
              <Link key={task.id} to={`/taches?t=${task.id}`} className="linked-chip">
                {task.kind === "validation" ? <IconValidation /> : <IconTasks />}
                <span>{task.title}</span>
                <em>
                  {task.assignee?.name ?? ""} · {statusText(task)}
                </em>
              </Link>
            ),
          )}
        </div>
      )}

      {editing?.task && (
        <TaskEditor
          draft={editing.task}
          context={context}
          onClose={() => setEditing(null)}
          onDone={() => {
            if (editing.index !== null) setCreated((c) => new Set(c).add(editing.index!));
            setEditing(null);
            void linked.refetch();
          }}
        />
      )}
      {editing?.workflow && (
        <WorkflowEditor
          draft={editing.workflow}
          context={context}
          onClose={() => setEditing(null)}
          onDone={() => {
            if (editing.index !== null) setCreated((c) => new Set(c).add(editing.index!));
            setEditing(null);
            void linked.refetch();
          }}
        />
      )}
    </section>
  );
}
