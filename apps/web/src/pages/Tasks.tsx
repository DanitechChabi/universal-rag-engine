// Workflows (ADR-0062) : mes tâches, celles que j'ai confiées, les circuits ; détail, décision, fil d'activité.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useRef, useState, type CSSProperties, type ReactNode } from "react";
import { Link, useSearchParams } from "react-router";
import { api, API, ApiError, del, post } from "../api";
import { useAuth } from "../auth";
import {
  IconBan,
  IconCalendar,
  IconCheck,
  IconCircle,
  IconCircleCheck,
  IconComment,
  IconDown,
  IconFile,
  IconFlag,
  IconLock,
  IconPlus,
  IconSend,
  IconTasks,
  IconTrash,
  IconUndo,
  IconUp,
  IconValidation,
  IconWaiting,
  IconWorkflow,
  IconX,
} from "../components/icons";
import { Panel, usePanelClose } from "../components/Panel";
import { t } from "../i18n";
import {
  cleanTask,
  cleanWorkflow,
  dueLabel,
  emptyTask,
  eventText,
  groupTasks,
  initials,
  LIMITS,
  moveStep,
  newStep,
  peopleQuery,
  PRIORITY_LABEL,
  progress,
  statusText,
  taskProblems,
  workflowFromTemplate,
  workflowProblems,
  workflowTemplatesQuery,
  WORKFLOW_LABEL,
  type Decision,
  type Person,
  type StepSummary,
  type Task,
  type TaskDraft,
  type TaskEvent,
  type TaskStatus,
  type View,
  type Workflow,
  type WorkflowDraft,
} from "../tasks";

const k = t.tasks;

function failure(err: unknown): string {
  return err instanceof ApiError ? err.message : t.assistant.actionFailed;
}

function invalidate(qc: ReturnType<typeof useQueryClient>) {
  void qc.invalidateQueries({ queryKey: ["tasks"] });
  void qc.invalidateQueries({ queryKey: ["workflows"] });
}

export function Tasks() {
  const { me } = useAuth();
  const [params, setParams] = useSearchParams();
  const view = (params.get("vue") as View | null) ?? "moi";
  const closed = params.get("etat") === "closes";
  const openTask = params.get("t");
  const openWorkflow = params.get("c");
  const [creating, setCreating] = useState<null | { kind: "task"; draft: TaskDraft } | { kind: "workflow"; draft: WorkflowDraft }>(
    null,
  );
  const [toast, setToast] = useState<string | null>(null);

  const list = useQuery({
    queryKey: ["tasks", "list", view, closed],
    queryFn: () =>
      api<{ items: (Task | Workflow)[]; admin: boolean }>(`/tasks?view=${view}&etat=${closed ? "closes" : "ouvertes"}`),
  });
  const summary = useQuery({ queryKey: ["tasks", "summary"], queryFn: () => api<{ open: number; unseen: number; overdue: number }>("/tasks/summary") });

  useEffect(() => {
    if (!toast) return;
    const id = window.setTimeout(() => setToast(null), 3200);
    return () => window.clearTimeout(id);
  }, [toast]);

  function setParam(changes: Record<string, string | null>) {
    const next = new URLSearchParams(params);
    for (const [key, value] of Object.entries(changes)) {
      if (value === null) next.delete(key);
      else next.set(key, value);
    }
    setParams(next, { replace: changes.t === undefined && changes.c === undefined });
  }

  const tabs: { key: View; label: string; count?: number }[] = [
    { key: "moi", label: k.tabs.mine, count: summary.data?.open },
    { key: "confiees", label: k.tabs.delegated },
    { key: "circuits", label: k.tabs.workflows },
    ...(list.data?.admin ? [{ key: "toutes" as View, label: k.tabs.all }] : []),
  ];
  const isWorkflows = view === "circuits";
  const tasks = isWorkflows ? [] : ((list.data?.items ?? []) as Task[]);
  const workflows = isWorkflows ? ((list.data?.items ?? []) as Workflow[]) : [];
  const groups = closed ? [{ key: "closed", label: k.closedGroup, items: tasks }] : groupTasks(tasks);
  let order = 0;

  return (
    <div className="page tasks-page">
      <div className="page-head">
        <div>
          <h1>{k.title}</h1>
          <p className="muted page-intro">{k.intro}</p>
        </div>
        <div className="tasks-head-actions">
          <button className="btn" type="button" onClick={() => setCreating({ kind: "workflow", draft: workflowFromTemplate(null, me!.user_id) })}>
            <IconWorkflow />
            {k.newWorkflow}
          </button>
          <button className="btn btn-primary" type="button" onClick={() => setCreating({ kind: "task", draft: emptyTask(me!.user_id) })}>
            <IconPlus />
            {k.newTask}
          </button>
        </div>
      </div>

      <div className="tasks-toolbar">
        <div className="tabs tasks-tabs" role="tablist" aria-label={k.title}>
          {tabs.map((tab) => (
            <button
              key={tab.key}
              type="button"
              role="tab"
              className="tab"
              aria-selected={view === tab.key}
              onClick={() => setParam({ vue: tab.key === "moi" ? null : tab.key })}
            >
              {tab.label}
              {!!tab.count && <span className="tab-count">{tab.count}</span>}
            </button>
          ))}
        </div>
        <div className="seg" role="group" aria-label={k.filter}>
          <button type="button" aria-pressed={!closed} onClick={() => setParam({ etat: null })}>
            {k.open}
          </button>
          <button type="button" aria-pressed={closed} onClick={() => setParam({ etat: "closes" })}>
            {k.closed}
          </button>
        </div>
      </div>

      {list.isError && (
        <div className="alert alert-error" role="alert">
          {k.loadError}
        </div>
      )}

      {list.isPending ? (
        <div className="task-list" aria-hidden>
          {[0, 1, 2].map((i) => (
            <div key={i} className="task-row task-row-skeleton" />
          ))}
        </div>
      ) : isWorkflows ? (
        workflows.length === 0 ? (
          <Empty icon={<IconWorkflow />} text={closed ? k.emptyClosed : k.emptyWorkflows} />
        ) : (
          <div className="workflow-grid">
            {workflows.map((w) => (
              <WorkflowCard key={w.id} workflow={w} index={order++} onOpen={() => setParam({ c: w.id })} />
            ))}
          </div>
        )
      ) : tasks.length === 0 ? (
        <Empty
          icon={<IconTasks />}
          text={closed ? k.emptyClosed : view === "moi" ? k.emptyMine : view === "confiees" ? k.emptyDelegated : k.emptyAll}
        />
      ) : (
        groups.map((group) => (
          <section key={group.key} className="task-group" aria-labelledby={`tg-${group.key}`}>
            <h2 id={`tg-${group.key}`} className={`task-group-title ${group.key === "late" ? "is-late" : ""}`}>
              {group.label}
              <span>{group.items.length}</span>
            </h2>
            <div className="task-list">
              {group.items.map((task) => (
                <TaskRow
                  key={task.id}
                  task={task}
                  index={order++}
                  showAssignee={view !== "moi"}
                  onOpen={() => setParam({ t: task.id })}
                  onToast={setToast}
                />
              ))}
            </div>
          </section>
        ))
      )}

      {openTask && <TaskPanel id={openTask} onClose={() => setParam({ t: null })} onOpenWorkflow={(id) => setParam({ t: null, c: id })} onToast={setToast} />}
      {openWorkflow && (
        <WorkflowPanel id={openWorkflow} onClose={() => setParam({ c: null })} onOpenTask={(id) => setParam({ c: null, t: id })} onToast={setToast} />
      )}
      {creating?.kind === "task" && (
        <TaskEditor
          draft={creating.draft}
          onClose={() => setCreating(null)}
          onDone={(task) => {
            setCreating(null);
            setToast(k.created(task.assignee?.name ?? ""));
          }}
        />
      )}
      {creating?.kind === "workflow" && (
        <WorkflowEditor
          draft={creating.draft}
          onClose={() => setCreating(null)}
          onDone={(w) => {
            setCreating(null);
            setToast(k.workflowCreated);
            setParam({ vue: "circuits", c: w.id });
          }}
        />
      )}
      {toast && (
        <div className="toast" role="status">
          {toast}
        </div>
      )}
    </div>
  );
}

function Empty({ icon, text }: { icon: ReactNode; text: string }) {
  return (
    <div className="agent-empty task-empty">
      {icon}
      <p>{text}</p>
    </div>
  );
}

export function PersonAvatar({ person, size = "sm" }: { person: Person | null; size?: "sm" | "md" }) {
  return (
    <span className={`person-avatar person-avatar-${size} ${person ? "" : "is-none"}`} title={person?.name ?? k.unassigned} aria-hidden>
      {person ? initials(person.name) : "?"}
    </span>
  );
}

function DueChip({ task }: { task: Pick<Task, "due_date" | "status"> }) {
  const due = dueLabel(task.due_date);
  if (!due) return null;
  const done = task.status === "terminee" || task.status === "annulee";
  return (
    <span className={`task-chip task-due ${done ? "" : `is-${due.tone}`}`}>
      <IconCalendar />
      {done ? new Date(task.due_date!).toLocaleDateString("fr-FR", { day: "numeric", month: "short" }) : due.text}
    </span>
  );
}

/** Case à cocher ronde : coche animée ; une validation ou une étape en attente montre son icône. */
function TaskCheck({ task, onToast }: { task: Task; onToast: (m: string) => void }) {
  const qc = useQueryClient();
  const done = task.status === "terminee";
  const mutation = useMutation({
    mutationFn: (status: TaskStatus) => post<Task>(`/tasks/${task.id}/status`, { status }),
    onSuccess: (saved) => {
      invalidate(qc);
      if (saved.status === "terminee") onToast(saved.workflow ? k.stepDone : k.done);
    },
    onError: (err) => onToast(failure(err)),
  });
  if (task.status === "bloquee") {
    return (
      <span className="task-check is-waiting" title={k.waiting}>
        <IconWaiting />
      </span>
    );
  }
  if (task.kind === "validation") {
    return (
      <span className={`task-check is-validation ${task.decision ? `is-${task.decision}` : ""}`} title={statusText(task)}>
        <IconValidation />
      </span>
    );
  }
  const locked = !task.can.status || task.status === "annulee" || (done && !!task.workflow);
  return (
    <button
      type="button"
      className={`task-check ${done ? "is-done" : ""} ${mutation.isPending ? "is-pending" : ""}`}
      disabled={locked || mutation.isPending}
      aria-pressed={done}
      aria-label={done ? k.reopen : k.markDone}
      title={done ? k.reopen : k.markDone}
      onClick={(e) => {
        e.stopPropagation();
        mutation.mutate(done ? "a_faire" : "terminee");
      }}
    >
      {done ? <IconCircleCheck /> : <IconCircle />}
    </button>
  );
}

function TaskRow({
  task,
  index,
  showAssignee,
  onOpen,
  onToast,
}: {
  task: Task;
  index: number;
  showAssignee: boolean;
  onOpen: () => void;
  onToast: (m: string) => void;
}) {
  const closed = task.status === "terminee" || task.status === "annulee";
  return (
    <article
      className={`task-row ${closed ? "is-closed" : ""} ${task.unseen ? "is-unseen" : ""} ${task.status === "annulee" ? "is-cancelled" : ""}`}
      style={{ "--i": index } as CSSProperties}
    >
      <TaskCheck task={task} onToast={onToast} />
      <button type="button" className="task-row-main" onClick={onOpen}>
        <span className="task-row-title">
          {task.unseen && <span className="unseen-dot" aria-label={k.unseen} />}
          {task.title}
        </span>
        <span className="task-row-meta">
          {task.kind === "validation" && (
            <span className={`task-chip task-kind ${task.decision ? `is-${task.decision}` : ""}`}>
              <IconValidation />
              {statusText(task)}
            </span>
          )}
          {task.kind === "tache" && task.status === "en_cours" && <span className="task-chip task-progress">{k.status.en_cours}</span>}
          {task.priority === "haute" && !closed && (
            <span className="task-chip task-high">
              <IconFlag />
              {k.high}
            </span>
          )}
          <DueChip task={task} />
          {task.workflow && (
            <span className="task-chip task-wf" title={task.workflow.title}>
              <IconWorkflow />
              {k.stepOf(task.workflow.position)} · {task.workflow.title}
            </span>
          )}
          {task.document && (
            <span className="task-chip" title={task.document.hidden ? k.documentHidden : (task.document.title ?? "")}>
              {task.document.hidden ? <IconLock /> : <IconFile />}
              {task.document.hidden ? k.documentHiddenShort : task.document.title}
            </span>
          )}
        </span>
      </button>
      {showAssignee ? <PersonAvatar person={task.assignee} /> : task.created_by && <span className="task-from muted small">{k.from(task.created_by.name)}</span>}
    </article>
  );
}

function Stepper({ steps, compact = false }: { steps: Pick<StepSummary, "id" | "title" | "status" | "decision" | "assignee" | "kind">[]; compact?: boolean }) {
  return (
    <ol className={`wf-steps ${compact ? "is-compact" : ""}`}>
      {steps.map((s, i) => {
        const state =
          s.status === "terminee" ? (s.decision === "refuse" ? "refused" : "done") : s.status === "annulee" ? "cancelled" : s.status === "bloquee" ? "pending" : "active";
        return (
          <li key={s.id} className={`wf-step is-${state} ${s.decision === "corrections" && s.status === "bloquee" ? "is-returned" : ""}`} style={{ "--i": i } as CSSProperties}>
            <span className="wf-mark" aria-hidden>
              {state === "done" ? <IconCheck /> : state === "refused" ? <IconX /> : state === "cancelled" ? <IconBan /> : s.kind === "validation" ? <IconValidation /> : <span className="wf-num">{i + 1}</span>}
            </span>
            <span className="wf-step-text">
              <strong>{s.title}</strong>
              <span>
                {s.assignee?.name ?? k.unassigned}
                {!compact && ` · ${statusText(s)}`}
              </span>
            </span>
          </li>
        );
      })}
    </ol>
  );
}

function WorkflowCard({ workflow, index, onOpen }: { workflow: Workflow; index: number; onOpen: () => void }) {
  const p = progress(workflow.steps);
  const current = workflow.steps.find((s) => s.status === "a_faire" || s.status === "en_cours");
  return (
    <article className={`workflow-card is-${workflow.status}`} style={{ "--i": index } as CSSProperties}>
      <button type="button" className="workflow-card-main" onClick={onOpen}>
        <span className="workflow-card-head">
          <span className="workflow-icon" aria-hidden>
            <IconWorkflow />
          </span>
          <span className="workflow-card-title">
            <strong>{workflow.title}</strong>
            <span className="muted small">{workflow.created_by ? k.launchedBy(workflow.created_by.name) : k.noAuthor}</span>
          </span>
          <span className={`wf-status is-${workflow.status}`}>{WORKFLOW_LABEL[workflow.status]}</span>
        </span>
        <span className="wf-bar" aria-hidden>
          <span style={{ width: `${workflow.status === "termine" ? 100 : p.percent}%` }} />
        </span>
        <Stepper steps={workflow.steps} compact />
        <span className="workflow-card-foot small">
          {current ? k.nowAt(current.title, current.assignee?.name ?? k.unassigned) : k.progressDone(p.done, p.total)}
        </span>
      </button>
    </article>
  );
}

// ---------------------------------------------------------------------------------------- détail

function ActivityFeed({ events, people, onComment }: { events: TaskEvent[]; people: Map<string, string>; onComment?: (body: string) => Promise<void> }) {
  const [body, setBody] = useState("");
  const [sending, setSending] = useState(false);
  const endRef = useRef<HTMLLIElement>(null);
  useEffect(() => {
    endRef.current?.scrollIntoView?.({ block: "nearest" });
  }, [events.length]);
  async function send() {
    if (!onComment || !body.trim()) return;
    setSending(true);
    try {
      await onComment(body.trim());
      setBody("");
    } finally {
      setSending(false);
    }
  }
  return (
    <section className="task-activity" aria-label={k.activity}>
      <h3 className="panel-section-title">{k.activity}</h3>
      <ol className="activity-list">
        {events.map((e, i) => (
          <li key={e.id} ref={i === events.length - 1 ? endRef : undefined} className={`activity-item is-${e.kind}`} style={{ "--i": Math.max(0, i - events.length + 8) } as CSSProperties}>
            {e.kind === "commentaire" || (e.kind === "decision" && e.body) ? <PersonAvatar person={e.actor} /> : <span className="activity-dot" aria-hidden />}
            <div className="activity-body">
              <p className="activity-line">
                <span>{eventText(e, people)}</span>
                <time dateTime={e.created_at} title={new Date(e.created_at).toLocaleString("fr-FR")}>
                  {relativeTime(e.created_at)}
                </time>
              </p>
              {e.body && <p className={`activity-text ${e.kind === "decision" ? `is-${String(e.data.decision)}` : ""}`}>{e.body}</p>}
            </div>
          </li>
        ))}
      </ol>
      {onComment && (
        <form
          className="comment-box"
          onSubmit={(e) => {
            e.preventDefault();
            void send();
          }}
        >
          <textarea
            className="input"
            rows={2}
            value={body}
            maxLength={LIMITS.comment}
            placeholder={k.commentPlaceholder}
            aria-label={k.comment}
            onChange={(e) => setBody(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) {
                e.preventDefault();
                void send();
              }
            }}
          />
          <button type="submit" className="btn btn-primary small" disabled={!body.trim() || sending} aria-label={k.send}>
            <IconSend />
            {k.send}
          </button>
        </form>
      )}
    </section>
  );
}

export function relativeTime(iso: string, now = Date.now()): string {
  const s = Math.round((now - new Date(iso).getTime()) / 1000);
  if (s < 60) return "à l'instant";
  if (s < 3600) return `il y a ${Math.round(s / 60)} min`;
  if (s < 86_400) return `il y a ${Math.round(s / 3600)} h`;
  return new Date(iso).toLocaleDateString("fr-FR", { day: "numeric", month: "short" });
}

function usePeopleNames(): Map<string, string> {
  const people = useQuery(peopleQuery);
  return useMemo(() => new Map((people.data?.items ?? []).map((p) => [p.id, p.name])), [people.data]);
}

function DecisionBox({ task, onDone }: { task: Task; onDone: (m: string) => void }) {
  const qc = useQueryClient();
  const [choice, setChoice] = useState<Decision | null>(null);
  const [comment, setComment] = useState("");
  const [error, setError] = useState<string | null>(null);
  const first = (task.workflow?.position ?? 0) === 1;
  const mutation = useMutation({
    mutationFn: () => post<Task>(`/tasks/${task.id}/decision`, { decision: choice, comment }),
    onSuccess: () => {
      invalidate(qc);
      onDone(choice === "approuve" ? k.approved : choice === "corrections" ? k.returned : k.refused);
      setChoice(null);
      setComment("");
    },
    onError: (err) => setError(failure(err)),
  });
  const needs = choice !== null && choice !== "approuve";
  const options: { key: Decision; label: string; icon: ReactNode; hide?: boolean }[] = [
    { key: "approuve", label: k.decide.approve, icon: <IconCheck /> },
    { key: "corrections", label: k.decide.corrections, icon: <IconUndo />, hide: !!task.workflow && first },
    { key: "refuse", label: k.decide.refuse, icon: <IconX /> },
  ];
  return (
    <section className="decision-box" aria-label={k.decide.title}>
      <div className="decision-head">
        <IconValidation />
        <div>
          <strong>{k.decide.title}</strong>
          <p className="muted small">{k.decide.hint}</p>
        </div>
      </div>
      <div className="decision-options" role="radiogroup" aria-label={k.decide.title}>
        {options
          .filter((o) => !o.hide)
          .map((o) => (
            <button
              key={o.key}
              type="button"
              role="radio"
              aria-checked={choice === o.key}
              className={`decision-option is-${o.key}`}
              onClick={() => {
                setChoice(o.key);
                setError(null);
              }}
            >
              {o.icon}
              {o.label}
            </button>
          ))}
      </div>
      {choice && (
        <div className="decision-confirm">
          <label className="field">
            <span>{needs ? k.decide.why : k.decide.note}</span>
            <textarea className="input" rows={2} maxLength={LIMITS.comment} value={comment} onChange={(e) => setComment(e.target.value)} placeholder={needs ? k.decide.whyPlaceholder : k.decide.notePlaceholder} aria-invalid={needs && !comment.trim() && !!error} />
          </label>
          {error && <p className="alert alert-error small">{error}</p>}
          <div className="decision-actions">
            <button type="button" className="btn btn-ghost small" onClick={() => setChoice(null)}>
              {k.cancel}
            </button>
            <button
              type="button"
              className={`btn small ${choice === "refuse" ? "btn-danger-solid" : "btn-primary"}`}
              disabled={mutation.isPending || (needs && !comment.trim())}
              onClick={() => mutation.mutate()}
            >
              {k.decide.confirm[choice]}
            </button>
          </div>
        </div>
      )}
    </section>
  );
}

function TaskPanel({ id, onClose, onOpenWorkflow, onToast }: { id: string; onClose: () => void; onOpenWorkflow: (id: string) => void; onToast: (m: string) => void }) {
  const qc = useQueryClient();
  const people = usePeopleNames();
  const query = useQuery({ queryKey: ["tasks", "detail", id], queryFn: () => api<Task>(`/tasks/${id}`) });
  const [editing, setEditing] = useState(false);
  const { closing, requestClose } = usePanelClose(onClose);
  useEffect(() => {
    // Ouvrir la tâche la marque « vue » : la pastille du menu se met à jour.
    if (query.data) void qc.invalidateQueries({ queryKey: ["tasks", "summary"] });
  }, [query.data?.id, qc]); // eslint-disable-line react-hooks/exhaustive-deps

  const status = useMutation({
    mutationFn: (s: TaskStatus) => post<Task>(`/tasks/${id}/status`, { status: s }),
    onSuccess: (saved) => {
      invalidate(qc);
      if (saved.status === "terminee") onToast(saved.workflow ? k.stepDone : k.done);
    },
    onError: (err) => onToast(failure(err)),
  });
  const remove = useMutation({
    mutationFn: () => del(`/tasks/${id}`),
    onSuccess: () => {
      invalidate(qc);
      onToast(k.deleted);
      requestClose(true);
    },
    onError: (err) => onToast(failure(err)),
  });

  const task = query.data;
  if (query.isError) {
    return (
      <Panel label={k.title} title={k.notFound} closing={closing} onRequestClose={() => requestClose()}>
        <p className="muted">{k.notFoundHint}</p>
      </Panel>
    );
  }
  if (!task) {
    return (
      <Panel label={k.title} title={<span className="skeleton-line" />} closing={closing} onRequestClose={() => requestClose()}>
        <div className="task-row task-row-skeleton" aria-hidden />
      </Panel>
    );
  }
  if (editing) {
    return (
      <TaskEditor
        task={task}
        draft={{
          title: task.title,
          description: task.description,
          kind: task.kind,
          priority: task.priority,
          due_date: task.due_date ?? "",
          assignee_id: task.assignee?.id ?? "",
          document_id: null,
          message_id: null,
          origin: "manuelle",
        }}
        onClose={() => setEditing(false)}
        onDone={() => {
          setEditing(false);
          onToast(k.saved);
        }}
      />
    );
  }
  const statuses: TaskStatus[] = ["a_faire", "en_cours", "terminee"];
  const closed = task.status === "terminee" || task.status === "annulee";
  return (
    <Panel
      label={task.title}
      className="task-panel"
      icon={
        <span className={`panel-kind is-${task.kind}`} aria-hidden>
          {task.kind === "validation" ? <IconValidation /> : <IconTasks />}
        </span>
      }
      title={task.title}
      subtitle={
        <>
          <span className={`status-pill is-${task.status} ${task.decision ? `is-${task.decision}` : ""}`}>{statusText(task)}</span>
          {task.created_by && <span>{k.createdBy(task.created_by.name, relativeTime(task.created_at))}</span>}
        </>
      }
      closing={closing}
      onRequestClose={() => requestClose()}
      foot={
        (task.can.edit || task.can.delete) && (
          <div className="agent-editor-actions">
            {task.can.delete && (
              <button
                type="button"
                className="btn btn-ghost btn-danger small"
                disabled={remove.isPending}
                onClick={() => window.confirm(k.confirmDelete) && remove.mutate()}
              >
                <IconTrash />
                {k.delete}
              </button>
            )}
            <span className="spacer" />
            {task.can.edit && (
              <button type="button" className="btn small" onClick={() => setEditing(true)}>
                {k.edit}
              </button>
            )}
          </div>
        )
      }
    >
      {task.description && <p className="task-description">{task.description}</p>}
      <dl className="task-facts">
        <div>
          <dt>{k.fields.assignee}</dt>
          <dd>
            <PersonAvatar person={task.assignee} /> {task.assignee?.name ?? k.unassigned}
            {task.assigned_to_me && <span className="muted"> ({k.you})</span>}
          </dd>
        </div>
        <div>
          <dt>{k.fields.due}</dt>
          <dd>{task.due_date ? <DueChip task={task} /> : <span className="muted">{k.noDue}</span>}</dd>
        </div>
        <div>
          <dt>{k.fields.priority}</dt>
          <dd className={task.priority === "haute" ? "is-high" : ""}>
            {task.priority === "haute" && <IconFlag />} {PRIORITY_LABEL[task.priority]}
          </dd>
        </div>
        {task.document && (
          <div>
            <dt>{k.fields.document}</dt>
            <dd>
              {task.document.hidden ? (
                <span className="muted" title={k.documentHidden}>
                  <IconLock /> {k.documentHidden}
                </span>
              ) : (
                <a href={`${API}/documents/${task.document.id}/open`} target="_blank" rel="noreferrer">
                  <IconFile /> {task.document.title}
                </a>
              )}
            </dd>
          </div>
        )}
        {task.conversation_id && (
          <div>
            <dt>{k.fields.origin}</dt>
            <dd>
              <Link to={`/?c=${task.conversation_id}`}>{k.openConversation}</Link>
            </dd>
          </div>
        )}
      </dl>

      {task.can.decide && <DecisionBox task={task} onDone={onToast} />}

      {task.kind === "tache" && task.can.status && !closed && (
        <div className="status-switch" role="radiogroup" aria-label={k.fields.status}>
          {statuses.map((s) => (
            <button key={s} type="button" role="radio" aria-checked={task.status === s} disabled={status.isPending} onClick={() => task.status !== s && status.mutate(s)}>
              {s === "terminee" && <IconCheck />}
              {k.status[s]}
            </button>
          ))}
        </div>
      )}
      {closed && task.can.status && !task.workflow && !(task.kind === "validation" && task.decision) && (
        <button type="button" className="btn btn-ghost small reopen-btn" onClick={() => status.mutate("a_faire")}>
          <IconUndo /> {k.reopen}
        </button>
      )}
      {task.status === "bloquee" && (
        <p className="alert alert-info small">
          <IconWaiting /> {k.blockedHint}
        </p>
      )}

      {task.workflow?.steps && (
        <section className="panel-workflow">
          <h3 className="panel-section-title">
            <button type="button" className="link-btn" onClick={() => onOpenWorkflow(task.workflow!.id)}>
              <IconWorkflow /> {task.workflow.title}
            </button>
            <span className={`wf-status is-${task.workflow.status}`}>{WORKFLOW_LABEL[task.workflow.status]}</span>
          </h3>
          <Stepper steps={task.workflow.steps} />
        </section>
      )}

      <ActivityFeed
        events={task.events ?? []}
        people={people}
        onComment={async (body) => {
          try {
            await post(`/tasks/${id}/comments`, { body });
            await qc.invalidateQueries({ queryKey: ["tasks", "detail", id] });
          } catch (err) {
            onToast(failure(err));
          }
        }}
      />
    </Panel>
  );
}

function WorkflowPanel({ id, onClose, onOpenTask, onToast }: { id: string; onClose: () => void; onOpenTask: (id: string) => void; onToast: (m: string) => void }) {
  const qc = useQueryClient();
  const people = usePeopleNames();
  const query = useQuery({ queryKey: ["workflows", id], queryFn: () => api<Workflow>(`/workflows/${id}`) });
  const { closing, requestClose } = usePanelClose(onClose);
  const cancel = useMutation({
    mutationFn: (reason: string) => post<Workflow>(`/workflows/${id}/cancel`, { reason }),
    onSuccess: () => {
      invalidate(qc);
      onToast(k.workflowCancelled);
    },
    onError: (err) => onToast(failure(err)),
  });
  const w = query.data;
  if (!w) {
    return (
      <Panel label={k.tabs.workflows} title={query.isError ? k.notFound : <span className="skeleton-line" />} closing={closing} onRequestClose={() => requestClose()}>
        {query.isError ? <p className="muted">{k.notFoundHint}</p> : <div className="task-row task-row-skeleton" aria-hidden />}
      </Panel>
    );
  }
  const p = progress(w.steps);
  return (
    <Panel
      label={w.title}
      className="task-panel"
      icon={
        <span className="panel-kind is-workflow" aria-hidden>
          <IconWorkflow />
        </span>
      }
      title={w.title}
      subtitle={
        <>
          <span className={`wf-status is-${w.status}`}>{WORKFLOW_LABEL[w.status]}</span>
          <span>{k.progressDone(p.done, p.total)}</span>
        </>
      }
      closing={closing}
      onRequestClose={() => requestClose()}
      foot={
        w.can_cancel && (
          <div className="agent-editor-actions">
            <button
              type="button"
              className="btn btn-ghost btn-danger small"
              disabled={cancel.isPending}
              onClick={() => {
                const reason = window.prompt(k.cancelReason);
                if (reason !== null) cancel.mutate(reason);
              }}
            >
              <IconBan />
              {k.cancelWorkflow}
            </button>
          </div>
        )
      }
    >
      {w.description && <p className="task-description">{w.description}</p>}
      <span className="wf-bar wf-bar-lg" aria-hidden>
        <span style={{ width: `${w.status === "termine" ? 100 : p.percent}%` }} />
      </span>
      <ol className="wf-detail">
        {w.steps.map((s, i) => {
          const due = dueLabel(s.due_date);
          return (
            <li key={s.id} className={`wf-detail-step is-${s.status} ${s.decision ? `is-${s.decision}` : ""}`} style={{ "--i": i } as CSSProperties}>
              <span className="wf-mark" aria-hidden>
                {s.status === "terminee" ? (s.decision === "refuse" ? <IconX /> : <IconCheck />) : s.status === "annulee" ? <IconBan /> : s.kind === "validation" ? <IconValidation /> : <span className="wf-num">{i + 1}</span>}
              </span>
              <button type="button" className="wf-detail-main" onClick={() => onOpenTask(s.id)}>
                <strong>{s.title}</strong>
                <span className="muted small">
                  {s.assignee?.name ?? k.unassigned} · {statusText(s)}
                  {due && s.status !== "terminee" ? ` · ${due.text}` : ""}
                </span>
              </button>
              {s.unseen && <span className="unseen-dot" aria-label={k.unseen} />}
            </li>
          );
        })}
      </ol>
      {w.document && (
        <p className="small">
          {w.document.hidden ? (
            <span className="muted">
              <IconLock /> {k.documentHidden}
            </span>
          ) : (
            <a href={`${API}/documents/${w.document.id}/open`} target="_blank" rel="noreferrer">
              <IconFile /> {w.document.title}
            </a>
          )}
        </p>
      )}
      <ActivityFeed events={w.events ?? []} people={people} />
    </Panel>
  );
}

// ---------------------------------------------------------------------------------------- éditeurs

function PersonSelect({ value, onChange, id, invalid }: { value: string; onChange: (v: string) => void; id?: string; invalid?: boolean }) {
  const people = useQuery(peopleQuery);
  return (
    <select id={id} className="input" value={value} onChange={(e) => onChange(e.target.value)} aria-invalid={invalid}>
      {!value && <option value="">{k.choosePerson}</option>}
      {(people.data?.items ?? []).map((p) => (
        <option key={p.id} value={p.id}>
          {p.me ? `${p.name} (${k.you})` : p.name}
        </option>
      ))}
    </select>
  );
}

function Counter({ value, max }: { value: string; max: number }) {
  return <span className={`counter ${value.length > max * 0.9 ? "is-near" : ""}`}>{value.length > max * 0.6 ? `${value.length} / ${max}` : ""}</span>;
}

export function TaskEditor({ task, draft: initial, onClose, onDone, context }: { task?: Task; draft: TaskDraft; onClose: () => void; onDone: (t: Task) => void; context?: ReactNode }) {
  const qc = useQueryClient();
  const { me } = useAuth();
  const [draft, setDraft] = useState(initial);
  const [tried, setTried] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const start = useRef(JSON.stringify(initial));
  const dirty = JSON.stringify(draft) !== start.current;
  const { closing, requestClose } = usePanelClose(onClose, () => !dirty || window.confirm(k.discard));
  const problems = taskProblems(draft);
  const set = <K extends keyof TaskDraft>(key: K, value: TaskDraft[K]) => setDraft((d) => ({ ...d, [key]: value }));
  const save = useMutation({
    mutationFn: () => {
      const body = cleanTask(draft);
      if (!task) return post<Task>("/tasks", body);
      return api<Task>(`/tasks/${task.id}`, {
        method: "PATCH",
        body: JSON.stringify({
          title: body.title,
          description: body.description,
          priority: body.priority,
          due_date: body.due_date,
          clear_due_date: !body.due_date,
          assignee_id: body.assignee_id || null,
        }),
      });
    },
    onSuccess: (saved) => {
      invalidate(qc);
      onDone(saved);
    },
    onError: (err) => setError(failure(err)),
  });
  const someoneElse = draft.assignee_id && draft.assignee_id !== me?.user_id;
  return (
    <Panel
      label={task ? k.editTitle : k.newTask}
      className="task-editor"
      icon={
        <span className={`panel-kind is-${draft.kind}`} aria-hidden>
          {draft.kind === "validation" ? <IconValidation /> : <IconTasks />}
        </span>
      }
      title={task ? k.editTitle : draft.origin === "suggestion" ? k.fromSuggestion : k.newTask}
      subtitle={task ? task.title : k.newTaskHint}
      closing={closing}
      onRequestClose={() => requestClose()}
      foot={
        <>
          {tried && problems.length > 0 && (
            <ul className="alert alert-error small form-problems">
              {problems.map((p) => (
                <li key={p}>{p}</li>
              ))}
            </ul>
          )}
          {error && <p className="alert alert-error small">{error}</p>}
          <div className="agent-editor-actions">
            <button type="button" className="btn btn-ghost" onClick={() => requestClose()}>
              {k.cancel}
            </button>
            <span className="spacer" />
            <button
              type="button"
              className="btn btn-primary"
              disabled={save.isPending}
              onClick={() => {
                setTried(true);
                setError(null);
                if (!problems.length) save.mutate();
              }}
            >
              {save.isPending ? <span className="spinner" /> : <IconCheck />}
              {task ? k.save : draft.kind === "validation" ? k.requestValidation : k.create}
            </button>
          </div>
        </>
      }
    >
      {context}
      {!task && (
        <div className="kind-switch" role="radiogroup" aria-label={k.fields.kind}>
          {(["tache", "validation"] as const).map((kind) => (
            <button key={kind} type="button" role="radio" aria-checked={draft.kind === kind} onClick={() => set("kind", kind)}>
              {kind === "validation" ? <IconValidation /> : <IconTasks />}
              <span>
                <strong>{k.kinds[kind]}</strong>
                <span className="muted small">{k.kindsHint[kind]}</span>
              </span>
            </button>
          ))}
        </div>
      )}
      <label className="field">
        <span className="field-row">
          {k.fields.title}
          <Counter value={draft.title} max={LIMITS.title} />
        </span>
        <input className="input" value={draft.title} maxLength={LIMITS.title} autoFocus={!draft.title} placeholder={draft.kind === "validation" ? k.validationPlaceholder : k.titlePlaceholder} onChange={(e) => set("title", e.target.value)} aria-invalid={tried && draft.title.trim().length < 3} />
      </label>
      <label className="field">
        <span className="field-row">
          {k.fields.description}
          <Counter value={draft.description} max={LIMITS.description} />
        </span>
        <textarea className="input" rows={4} value={draft.description} maxLength={LIMITS.description} placeholder={k.descriptionPlaceholder} onChange={(e) => set("description", e.target.value)} />
      </label>
      <div className="field-grid">
        <label className="field">
          <span>{draft.kind === "validation" ? k.fields.validator : k.fields.assignee}</span>
          <PersonSelect value={draft.assignee_id} onChange={(v) => set("assignee_id", v)} invalid={tried && !draft.assignee_id} />
        </label>
        <label className="field">
          <span>{k.fields.due}</span>
          <input className="input" type="date" value={draft.due_date} onChange={(e) => set("due_date", e.target.value)} />
        </label>
      </div>
      <div className="field">
        <span>{k.fields.priority}</span>
        <div className="seg seg-wide" role="radiogroup" aria-label={k.fields.priority}>
          {(["basse", "normale", "haute"] as const).map((p) => (
            <button key={p} type="button" role="radio" aria-checked={draft.priority === p} aria-pressed={draft.priority === p} className={p === "haute" ? "is-high" : ""} onClick={() => set("priority", p)}>
              {p === "haute" && <IconFlag />}
              {PRIORITY_LABEL[p]}
            </button>
          ))}
        </div>
      </div>
      {someoneElse && (
        <p className="field-hint muted small privacy-note">
          <IconComment /> {k.privacyNote}
        </p>
      )}
    </Panel>
  );
}

export function WorkflowEditor({ draft: initial, onClose, onDone, context }: { draft: WorkflowDraft; onClose: () => void; onDone: (w: Workflow) => void; context?: ReactNode }) {
  const qc = useQueryClient();
  const { me } = useAuth();
  const templates = useQuery(workflowTemplatesQuery);
  const [draft, setDraft] = useState(initial);
  const [tried, setTried] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const start = useRef(JSON.stringify(initial));
  const dirty = JSON.stringify(draft) !== start.current;
  const { closing, requestClose } = usePanelClose(onClose, () => !dirty || window.confirm(k.discard));
  const problems = workflowProblems(draft);
  const save = useMutation({
    mutationFn: () => post<Workflow>("/workflows", cleanWorkflow(draft)),
    onSuccess: (w) => {
      invalidate(qc);
      onDone(w);
    },
    onError: (err) => setError(failure(err)),
  });
  const setStep = (i: number, change: Partial<WorkflowDraft["steps"][number]>) =>
    setDraft((d) => ({ ...d, steps: d.steps.map((s, j) => (j === i ? { ...s, ...change } : s)) }));
  return (
    <Panel
      label={k.newWorkflow}
      className="task-editor"
      icon={
        <span className="panel-kind is-workflow" aria-hidden>
          <IconWorkflow />
        </span>
      }
      title={k.newWorkflow}
      subtitle={k.workflowHint}
      closing={closing}
      onRequestClose={() => requestClose()}
      foot={
        <>
          {tried && problems.length > 0 && (
            <ul className="alert alert-error small form-problems">
              {problems.map((p) => (
                <li key={p}>{p}</li>
              ))}
            </ul>
          )}
          {error && <p className="alert alert-error small">{error}</p>}
          <div className="agent-editor-actions">
            <button type="button" className="btn btn-ghost" onClick={() => requestClose()}>
              {k.cancel}
            </button>
            <span className="spacer" />
            <button
              type="button"
              className="btn btn-primary"
              disabled={save.isPending}
              onClick={() => {
                setTried(true);
                setError(null);
                if (!problems.length) save.mutate();
              }}
            >
              {save.isPending ? <span className="spinner" /> : <IconWorkflow />}
              {k.launch}
            </button>
          </div>
        </>
      }
    >
      {context}
      <div className="field">
        <span>{k.fields.template}</span>
        <div className="wf-templates" role="radiogroup" aria-label={k.fields.template}>
          {(templates.data?.items ?? []).map((tpl) => (
            <button
              key={tpl.key}
              type="button"
              role="radio"
              aria-checked={draft.template === tpl.key}
              className="wf-template"
              onClick={() => {
                const fresh = workflowFromTemplate(tpl, me!.user_id);
                setDraft((d) => ({ ...d, template: tpl.key, title: d.title || tpl.name, steps: fresh.steps }));
              }}
            >
              <strong>{tpl.name}</strong>
              <span className="muted small">{tpl.description}</span>
              <span className="wf-template-steps" aria-hidden>
                {tpl.steps.map((s, i) => (
                  <i key={i} className={s.kind === "validation" ? "is-validation" : ""} />
                ))}
              </span>
            </button>
          ))}
        </div>
      </div>
      <label className="field">
        <span className="field-row">
          {k.fields.workflowTitle}
          <Counter value={draft.title} max={LIMITS.title} />
        </span>
        <input className="input" value={draft.title} maxLength={LIMITS.title} placeholder={k.workflowPlaceholder} onChange={(e) => setDraft((d) => ({ ...d, title: e.target.value }))} aria-invalid={tried && draft.title.trim().length < 3} />
      </label>
      <label className="field">
        <span>{k.fields.description}</span>
        <textarea className="input" rows={2} maxLength={LIMITS.description} value={draft.description} onChange={(e) => setDraft((d) => ({ ...d, description: e.target.value }))} placeholder={k.descriptionPlaceholder} />
      </label>
      <fieldset className="agent-section">
        <legend>{k.steps(draft.steps.length)}</legend>
        <ol className="wf-edit-steps">
          {draft.steps.map((s, i) => (
            <li key={s.key} className="wf-edit-step">
              <span className="wf-mark" aria-hidden>
                {s.kind === "validation" ? <IconValidation /> : <span className="wf-num">{i + 1}</span>}
              </span>
              <div className="wf-edit-fields">
                <div className="wf-edit-row">
                  <input className="input" value={s.title} maxLength={LIMITS.title} aria-label={k.stepTitle(i + 1)} placeholder={k.stepPlaceholder} onChange={(e) => setStep(i, { title: e.target.value })} aria-invalid={tried && s.title.trim().length < 3} />
                  <div className="seg seg-sm" role="radiogroup" aria-label={k.fields.kind}>
                    {(["tache", "validation"] as const).map((kind) => (
                      <button key={kind} type="button" role="radio" aria-checked={s.kind === kind} aria-pressed={s.kind === kind} onClick={() => setStep(i, { kind })}>
                        {k.kinds[kind]}
                      </button>
                    ))}
                  </div>
                </div>
                <div className="wf-edit-row">
                  <PersonSelect value={s.assignee_id} onChange={(v) => setStep(i, { assignee_id: v })} />
                  <input className="input wf-date" type="date" value={s.due_date} aria-label={k.fields.due} onChange={(e) => setStep(i, { due_date: e.target.value })} />
                  <span className="wf-edit-tools">
                    <button type="button" className="icon-btn" disabled={i === 0} onClick={() => setDraft((d) => ({ ...d, steps: moveStep(d.steps, i, -1) }))} aria-label={k.moveUp} title={k.moveUp}>
                      <IconUp />
                    </button>
                    <button type="button" className="icon-btn" disabled={i === draft.steps.length - 1} onClick={() => setDraft((d) => ({ ...d, steps: moveStep(d.steps, i, 1) }))} aria-label={k.moveDown} title={k.moveDown}>
                      <IconDown />
                    </button>
                    <button type="button" className="icon-btn" disabled={draft.steps.length <= 2} onClick={() => setDraft((d) => ({ ...d, steps: d.steps.filter((_, j) => j !== i) }))} aria-label={k.removeStep} title={k.removeStep}>
                      <IconTrash />
                    </button>
                  </span>
                </div>
              </div>
            </li>
          ))}
        </ol>
        {draft.steps.length < LIMITS.steps && (
          <button type="button" className="btn btn-ghost small agent-add" onClick={() => setDraft((d) => ({ ...d, steps: [...d.steps, newStep(me!.user_id)] }))}>
            <IconPlus /> {k.addStep}
          </button>
        )}
        <p className="field-hint muted small">{k.stepsHint}</p>
      </fieldset>
    </Panel>
  );
}
