// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Agents IA personnalisés (ADR-0060) : galerie (mes agents, partagés, modèles) et éditeur en panneau.
import { PageHead } from "../components/PageHead";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState, type CSSProperties } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";
import { api, ApiError, del, post, put } from "../api";
import {
  agentsQuery,
  applyPrepared,
  cleanDraft,
  COLORS,
  draftFrom,
  draftOf,
  draftProblems,
  groupAgents,
  ICON_KEYS,
  LIMITS,
  mySpacesQuery,
  NEED,
  scopeLabel,
  templatesQuery,
  type Agent,
  type AgentDraft,
  type AgentTemplate,
  type PreparedAgent,
  type Visibility,
} from "../agents";
import { useAuth } from "../auth";
import { AgentAvatar } from "../components/AgentAvatar";
import { Findings, NeedStep } from "../components/AgentExpress";
import { AGENT_ICONS, IconChevron, IconFolder, IconGlobe, IconLock, IconPlus, IconSparkle, IconTrash, IconX, SPACE_ICONS } from "../components/icons";
import { AGENT_MODES, MODE_ICONS, isAgentMode } from "../components/modes";
import { t } from "../i18n";
import { useToast } from "../toast";

const g = t.agents;
const a = t.assistant;

type Editing = { agent: Agent | null; draft: AgentDraft; template: AgentTemplate | null };

export function Agents() {
  const agents = useQuery(agentsQuery);
  const templates = useQuery(templatesQuery);
  const [editing, setEditing] = useState<Editing | null>(null);
  const [toast, setToast] = useToast(3200);
  const [params, setParams] = useSearchParams();

  // Lien direct « /agents?modifier=<id> » (depuis l'assistant) : ouvre l'éditeur de cet agent.
  const wanted = params.get("modifier");
  useEffect(() => {
    if (!wanted || !agents.data) return;
    const found = agents.data.items.find((x) => x.id === wanted && x.can_edit);
    if (found) setEditing({ agent: found, draft: draftOf(found), template: null });
    setParams({}, { replace: true });
  }, [wanted, agents.data, setParams]);

  const { mine, shared } = groupAgents(agents.data?.items ?? []);
  const canShare = !!agents.data?.can_share;
  let order = 0; // apparition décalée des cartes, d'une rangée à l'autre

  return (
    <div className="page agents-page">
      <PageHead title={g.title} intro={g.intro}>
        <button className="btn btn-primary" type="button" onClick={() => setEditing({ agent: null, draft: draftFrom(), template: null })}>
          <IconPlus />
          {g.create}
        </button>
      </PageHead>

      {agents.isError && (
        <div className="alert alert-error" role="alert">
          {g.loadError}
        </div>
      )}

      <section className="agent-row" aria-labelledby="agents-mine">
        <h2 id="agents-mine">{g.mine}</h2>
        {agents.isPending ? (
          <div className="agent-grid">
            {[0, 1, 2].map((i) => (
              <div key={i} className="agent-card agent-card-skeleton" aria-hidden />
            ))}
          </div>
        ) : mine.length === 0 ? (
          <div className="agent-empty">
            <IconSparkle />
            <p>{g.emptyMine}</p>
          </div>
        ) : (
          <div className="agent-grid">
            {mine.map((x) => (
              <AgentCard key={x.id} agent={x} index={order++} onEdit={() => setEditing({ agent: x, draft: draftOf(x), template: null })} />
            ))}
          </div>
        )}
      </section>

      {shared.length > 0 && (
        <section className="agent-row" aria-labelledby="agents-shared">
          <h2 id="agents-shared">{g.shared}</h2>
          <div className="agent-grid">
            {shared.map((x) => (
              <AgentCard key={x.id} agent={x} index={order++} onEdit={() => setEditing({ agent: x, draft: draftOf(x), template: null })} />
            ))}
          </div>
        </section>
      )}

      {(templates.data?.items.length ?? 0) > 0 && (
        <section className="agent-row" aria-labelledby="agents-templates">
          <h2 id="agents-templates">{g.templates}</h2>
          <p className="muted small agent-row-hint">{g.templatesHint}</p>
          <div className="agent-grid">
            {templates.data!.items.map((tpl) => (
              <article key={tpl.key} className={`agent-card agent-card-template tint-${tpl.color}`} style={{ "--i": order++ } as CSSProperties}>
                <div className="agent-card-top">
                  <AgentAvatar icon={tpl.icon} color={tpl.color} size="lg" />
                  <div className="agent-card-title">
                    <h3>{tpl.name}</h3>
                    <ModeBadge task={tpl.default_task} />
                  </div>
                </div>
                <p className="agent-card-desc">{tpl.description}</p>
                <div className="agent-card-actions">
                  <button className="btn small" type="button" onClick={() => setEditing({ agent: null, draft: draftFrom(tpl), template: tpl })}>
                    {g.use}
                  </button>
                </div>
              </article>
            ))}
          </div>
        </section>
      )}

      {editing && (
        <AgentEditor
          key={editing.agent?.id ?? editing.template?.key ?? "new"}
          editing={editing}
          canShare={canShare}
          onClose={() => setEditing(null)}
          onDone={(message) => {
            setEditing(null);
            setToast(message);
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

function ModeBadge({ task }: { task: string }) {
  if (!isAgentMode(task)) return null;
  return (
    <span className="agent-mode">
      {MODE_ICONS[task]}
      {a.modes[task]!.label}
    </span>
  );
}

function AgentCard({ agent, index, onEdit }: { agent: Agent; index: number; onEdit: () => void }) {
  return (
    <article className={`agent-card tint-${agent.color}`} style={{ "--i": index } as CSSProperties}>
      <div className="agent-card-top">
        <AgentAvatar icon={agent.icon} color={agent.color} size="lg" />
        <div className="agent-card-title">
          <h3>{agent.name}</h3>
          <ModeBadge task={agent.default_task} />
        </div>
      </div>
      {agent.description && <p className="agent-card-desc">{agent.description}</p>}
      <div className="agent-card-meta">
        <span className="agent-meta" title={g.scope}>
          <IconFolder />
          {scopeLabel(agent.scope)}
        </span>
        {agent.visibility === "private" ? (
          <span className="agent-meta">
            <IconLock />
            {g.visibility.private}
          </span>
        ) : (
          <span className="agent-meta agent-meta-shared">
            <IconGlobe />
            {g.visibility[agent.visibility]}
          </span>
        )}
        {!agent.mine && agent.owner?.name && <span className="agent-meta">{g.by(agent.owner.name)}</span>}
      </div>
      <div className="agent-card-actions">
        <Link className="btn btn-primary small" to={`/?agent=${agent.id}`} state={{ fresh: Date.now() }}>
          {g.chat}
        </Link>
        {agent.can_edit && (
          <button className="btn btn-ghost small" type="button" onClick={onEdit} aria-label={`${g.edit} : ${agent.name}`}>
            {g.edit}
          </button>
        )}
      </div>
    </article>
  );
}

type Principal = { id: string; name: string };

function AgentEditor({ editing, canShare, onClose, onDone }: { editing: Editing; canShare: boolean; onClose: () => void; onDone: (message: string) => void }) {
  const qc = useQueryClient();
  const navigate = useNavigate();
  const { me } = useAuth();
  const { agent, template } = editing;
  const [draft, setDraft] = useState<AgentDraft>(editing.draft);
  const initial = useRef(JSON.stringify(editing.draft));
  const dirty = JSON.stringify(draft) !== initial.current;
  const readOnly = !!agent && !agent.can_edit;
  const [error, setError] = useState<string | null>(null);
  const [tried, setTried] = useState(false);
  const problems = draftProblems(draft);
  // Nouvel agent : une phrase, une proposition à relire, puis tous les réglages si on les demande (ADR-0104).
  const [stage, setStage] = useState<"besoin" | "relire" | "complet">(agent || template ? "complet" : "besoin");
  const [need, setNeed] = useState("");
  const [short, setShort] = useState(false);
  const [found, setFound] = useState<PreparedAgent | null>(null);
  const full = stage === "complet";

  const spaces = useQuery(mySpacesQuery);
  const models = useQuery({
    queryKey: ["models"],
    queryFn: () => api<{ items: { id: string; name: string; locality: "local" | "external" }[]; web_search?: boolean }>("/models"),
    staleTime: 30_000,
  });
  const webAvailable = !!(models.data?.web_search ?? me?.web_search);
  const users = useQuery({
    queryKey: ["users"],
    queryFn: () => api<{ items: { id: string; display_name: string; status: string }[] }>("/users"),
    enabled: canShare && draft.visibility === "shared",
  });
  const groups = useQuery({
    queryKey: ["groups"],
    queryFn: () => api<{ items: { id: string; name: string }[] }>("/groups"),
    enabled: canShare && draft.visibility === "shared",
  });

  const set = <K extends keyof AgentDraft>(key: K, value: AgentDraft[K]) => setDraft((d) => ({ ...d, [key]: value }));

  // Panneau : <dialog> modal (focus piégé, Échap), fermeture animée.
  const ref = useRef<HTMLDialogElement>(null);
  const [closing, setClosing] = useState(false);
  useEffect(() => {
    const d = ref.current;
    if (d && !d.open) d.showModal();
  }, []);
  function requestClose(force = false) {
    if (!force && dirty && !readOnly && !window.confirm(g.discard)) return;
    const reduced = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    if (reduced) return onClose();
    setClosing(true);
    window.setTimeout(onClose, 200);
  }

  const save = useMutation({
    mutationFn: (body: AgentDraft) => (agent ? put<Agent>(`/agents/${agent.id}`, body) : post<Agent>("/agents", body)),
    onSuccess: (saved) => {
      void qc.invalidateQueries({ queryKey: ["agents"] });
      void qc.invalidateQueries({ queryKey: ["conversations"] });
      if (found)
        navigate(`/?agent=${saved.id}`, { state: { fresh: Date.now() } }); // essayé aussitôt
      else onDone(agent ? g.saved : g.created(saved.name));
    },
    onError: (err) => setError(err instanceof ApiError ? err.message : t.assistant.actionFailed),
  });
  const remove = useMutation({
    mutationFn: () => del(`/agents/${agent!.id}`),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["agents"] });
      void qc.invalidateQueries({ queryKey: ["conversations"] });
      onDone(g.deleted);
    },
    onError: (err) => setError(err instanceof ApiError ? err.message : t.assistant.actionFailed),
  });

  const prepare = useMutation({
    mutationFn: (said: string) => post<PreparedAgent>("/agents/prepare", { need: said }),
    onSuccess: (got) => {
      setFound(got);
      setDraft((d) => applyPrepared(d, got));
      setStage("relire");
    },
    onError: (err) => setError(err instanceof ApiError ? err.message : t.assistant.actionFailed),
  });
  function startPreparing() {
    const said = need.trim();
    setError(null);
    setShort(said.length < NEED.min);
    if (said.length >= NEED.min && !prepare.isPending) prepare.mutate(said);
  }

  function submit() {
    if (stage === "besoin") return startPreparing();
    setTried(true);
    setError(null);
    if (problems.length) return;
    save.mutate(cleanDraft(draft));
  }

  function setVisibility(v: Visibility) {
    // L'espace « Mes documents » n'a de sens que pour soi : retiré d'un agent partagé.
    const personal = new Set((spaces.data?.items ?? []).filter((s) => s.kind === "personnel").map((s) => s.id));
    setDraft((d) => ({
      ...d,
      visibility: v,
      scope: v === "private" ? d.scope : { ...d.scope, space_ids: d.scope.space_ids.filter((id) => !personal.has(id)) },
    }));
  }

  function toggleSpace(id: string, on: boolean) {
    const ids = new Set(draft.scope.space_ids);
    if (on) ids.add(id);
    else ids.delete(id);
    set("scope", { ...draft.scope, space_ids: [...ids] });
  }

  function togglePrincipal(type: "user" | "group", id: string, on: boolean) {
    const rest = draft.grants.filter((x) => !(x.principal_type === type && x.principal_id === id));
    set("grants", on ? [...rest, { principal_type: type, principal_id: id }] : rest);
  }

  const shownSpaces = (spaces.data?.items ?? []).filter((s) => s.kind !== "personnel" || draft.visibility === "private");
  // Un espace déjà retenu mais que je ne vois plus reste affiché (et retirable) avec son nom.
  const knownIds = new Set(shownSpaces.map((s) => s.id));
  const hiddenSpaces = (agent?.scope.spaces ?? []).filter((s) => draft.scope.space_ids.includes(s.id) && !knownIds.has(s.id));
  const scopeNames = {
    spaces: [...shownSpaces, ...hiddenSpaces].filter((s) => draft.scope.space_ids.includes(s.id)).map((s) => ({ id: s.id, name: s.name, kind: s.kind })),
    sources: agent?.scope.sources.filter((s) => draft.scope.source_ids.includes(s.id)) ?? [],
  };
  const starters = draft.starters.length ? draft.starters : [""];
  const instructionsLength = draft.instructions.trim().length;
  const principals: { type: "user" | "group"; items: Principal[] }[] = [
    { type: "group", items: (groups.data?.items ?? []).map((x) => ({ id: x.id, name: g.groupLabel(x.name) })) },
    {
      type: "user",
      items: (users.data?.items ?? []).filter((u) => u.status === "active" && u.id !== me?.user_id).map((u) => ({ id: u.id, name: u.display_name })),
    },
  ];

  return (
    <dialog
      ref={ref}
      className={`agent-editor ${closing ? "is-closing" : ""}`}
      aria-labelledby="agent-editor-title"
      onCancel={(e) => {
        e.preventDefault();
        requestClose();
      }}
      onClick={(e) => e.target === ref.current && requestClose()}
    >
      <form
        className="agent-editor-panel"
        onSubmit={(e) => {
          e.preventDefault();
          submit();
        }}
        noValidate
      >
        <header className="agent-editor-head">
          <div>
            <h2 id="agent-editor-title">{agent ? (readOnly ? agent.name : g.editTitle) : g.newTitle}</h2>
            {template && <p className="small muted">{g.fromTemplate(template.name)}</p>}
          </div>
          <button type="button" className="icon-btn" onClick={() => requestClose()} aria-label={g.close} title={g.close}>
            <IconX />
          </button>
        </header>

        <div className="agent-editor-body">
          {stage === "besoin" && (
            <NeedStep
              need={need}
              onChange={(v) => {
                setNeed(v);
                setShort(false);
              }}
              onPrepare={startPreparing}
              pending={prepare.isPending}
              short={short}
              error={error}
            />
          )}
          {/* Aperçu : la carte telle qu'elle apparaîtra, mise à jour pendant la saisie. */}
          {stage !== "besoin" && (
            <div className={`agent-preview tint-${draft.color}`} aria-label={g.preview}>
              <AgentAvatar key={`${draft.icon}-${draft.color}`} icon={draft.icon} color={draft.color} size="xl" />
              <div className="agent-preview-text">
                <strong>{draft.name.trim() || g.namePlaceholder}</strong>
                <span>{draft.description.trim() || g.descriptionPlaceholder}</span>
                <span className="agent-preview-meta">
                  <ModeBadge task={draft.default_task} />
                  <span className="agent-meta">
                    <IconFolder />
                    {scopeLabel(scopeNames)}
                  </span>
                </span>
              </div>
            </div>
          )}

          {stage === "relire" && found && (
            <Findings
              draft={draft}
              found={found}
              onDrop={(q) =>
                set(
                  "starters",
                  draft.starters.filter((x) => x !== q),
                )
              }
            />
          )}

          {readOnly && <p className="alert alert-info small">{g.readOnly}</p>}

          {stage !== "besoin" && (
            <>
              <fieldset className="agent-section" disabled={readOnly}>
                {full && <legend>{g.identity}</legend>}
                <label className="field">
                  <span>{g.name}</span>
                  <input
                    className="input"
                    value={draft.name}
                    maxLength={LIMITS.name}
                    placeholder={g.namePlaceholder}
                    onChange={(e) => set("name", e.target.value)}
                    aria-invalid={tried && draft.name.trim().length < 2}
                    autoFocus={!agent && full}
                  />
                </label>
                <label className="field">
                  <span>{g.description}</span>
                  <input
                    className="input"
                    value={draft.description}
                    maxLength={LIMITS.description}
                    placeholder={g.descriptionPlaceholder}
                    onChange={(e) => set("description", e.target.value)}
                  />
                </label>
                {full && (
                  <>
                    <div className="field">
                      <span id="agent-icon-label">{g.icon}</span>
                      <div className="agent-icons" role="radiogroup" aria-labelledby="agent-icon-label">
                        {ICON_KEYS.map((key) => {
                          const Icon = AGENT_ICONS[key]!;
                          return (
                            <label key={key} className={`agent-icon-choice tint-${draft.color}`} title={g.iconNames[key] ?? key}>
                              <input
                                type="radio"
                                name="agent-icon"
                                value={key}
                                aria-label={g.iconNames[key] ?? key}
                                checked={draft.icon === key}
                                onChange={() => set("icon", key)}
                              />
                              <Icon />
                            </label>
                          );
                        })}
                      </div>
                    </div>
                    <div className="field">
                      <span id="agent-color-label">{g.color}</span>
                      <div className="agent-colors" role="radiogroup" aria-labelledby="agent-color-label">
                        {COLORS.map((c) => (
                          <label key={c} className={`agent-color-choice tint-${c}`} title={g.colors[c]}>
                            <input
                              type="radio"
                              name="agent-color"
                              value={c}
                              checked={draft.color === c}
                              onChange={() => set("color", c)}
                              aria-label={g.colors[c]}
                            />
                            <span />
                          </label>
                        ))}
                      </div>
                    </div>
                  </>
                )}
              </fieldset>

              <fieldset className="agent-section" disabled={readOnly}>
                {full && <legend>{g.behaviour}</legend>}
                <label className="field">
                  <span className="field-row">
                    {g.instructions}
                    <span className={`counter ${instructionsLength > LIMITS.instructions * 0.9 ? "is-near" : ""}`} aria-live="polite">
                      {g.counter(instructionsLength, LIMITS.instructions)}
                    </span>
                  </span>
                  <textarea
                    className="input agent-instructions"
                    rows={7}
                    value={draft.instructions}
                    maxLength={LIMITS.instructions}
                    placeholder={g.instructionsPlaceholder}
                    onChange={(e) => set("instructions", e.target.value)}
                    aria-describedby="agent-instructions-hint"
                  />
                  <span id="agent-instructions-hint" className="small muted field-hint">
                    {g.instructionsHint}
                  </span>
                </label>
                {full && (
                  <>
                    <div className="field">
                      <span id="agent-mode-label">{g.defaultMode}</span>
                      <div className="agent-modes" role="radiogroup" aria-labelledby="agent-mode-label">
                        {AGENT_MODES.map((m) => (
                          <label key={m} className="agent-mode-choice" title={a.modes[m]!.hint}>
                            <input type="radio" name="agent-mode" value={m} checked={draft.default_task === m} onChange={() => set("default_task", m)} />
                            {MODE_ICONS[m]}
                            <span>{a.modes[m]!.label}</span>
                          </label>
                        ))}
                      </div>
                    </div>
                    <div className="field">
                      <span>{g.starters}</span>
                      <span className="small muted field-hint">{g.startersHint}</span>
                      <ol className="agent-starters">
                        {starters.map((s, i) => (
                          <li key={i}>
                            <input
                              className="input"
                              value={s}
                              maxLength={LIMITS.starter}
                              placeholder={g.starterPlaceholder(i + 1)}
                              aria-label={g.starterPlaceholder(i + 1)}
                              onChange={(e) =>
                                set(
                                  "starters",
                                  starters.map((x, j) => (j === i ? e.target.value : x)),
                                )
                              }
                            />
                            {(starters.length > 1 || s) && (
                              <button
                                type="button"
                                className="icon-btn"
                                aria-label={g.removeStarter(i + 1)}
                                title={g.removeStarter(i + 1)}
                                onClick={() =>
                                  set(
                                    "starters",
                                    starters.filter((_, j) => j !== i),
                                  )
                                }
                              >
                                <IconTrash />
                              </button>
                            )}
                          </li>
                        ))}
                      </ol>
                      {starters.length < LIMITS.starters && (
                        <button type="button" className="btn btn-ghost small agent-add" onClick={() => set("starters", [...starters, ""])}>
                          <IconPlus />
                          {g.addStarter}
                        </button>
                      )}
                    </div>
                    {(models.data?.items.length ?? 0) > 1 && (
                      <label className="field">
                        <span>{g.model}</span>
                        <select className="input" value={draft.model_id ?? ""} onChange={(e) => set("model_id", e.target.value || null)}>
                          <option value="">{g.autoModel}</option>
                          {models.data!.items.map((x) => (
                            <option key={x.id} value={x.id}>
                              {x.name} ({x.locality === "local" ? a.local : a.external})
                            </option>
                          ))}
                        </select>
                      </label>
                    )}
                    {webAvailable && (
                      <label className="check agent-check">
                        <input type="checkbox" checked={draft.web} onChange={(e) => set("web", e.target.checked)} />
                        <span>
                          <strong>{g.web}</strong>
                          <span className="small muted">{g.webHint}</span>
                        </span>
                      </label>
                    )}
                  </>
                )}
              </fieldset>

              {full && (
                <fieldset className="agent-section" disabled={readOnly}>
                  <legend>{g.scope}</legend>
                  <p className="small muted field-hint">{g.scopeHint}</p>
                  {spaces.data && shownSpaces.length + hiddenSpaces.length === 0 ? (
                    <p className="small muted">{g.noSpaces}</p>
                  ) : (
                    <div className="agent-spaces">
                      {[...shownSpaces, ...hiddenSpaces.map((s) => ({ ...s, description: null, sources: 0, member: true }))].map((s) => {
                        const Icon = SPACE_ICONS[s.kind] ?? IconFolder;
                        return (
                          <label key={s.id} className="agent-space-choice">
                            <input type="checkbox" checked={draft.scope.space_ids.includes(s.id)} onChange={(e) => toggleSpace(s.id, e.target.checked)} />
                            <span className="agent-space-icon">
                              <Icon />
                            </span>
                            <span className="agent-space-text">
                              <strong>{s.name}</strong>
                              <span className="small muted">
                                {g.spaceKinds[s.kind]}
                                {!s.member && ` · ${g.notMember}`}
                              </span>
                            </span>
                          </label>
                        );
                      })}
                    </div>
                  )}
                  {draft.scope.space_ids.length === 0 && draft.scope.source_ids.length === 0 && (
                    <p className="small agent-scope-all">
                      <IconFolder /> {g.scopeAll}
                    </p>
                  )}
                  {draft.scope.source_ids.length > 0 && <p className="small muted">{g.sourcesKept(draft.scope.source_ids.length)}</p>}
                </fieldset>
              )}

              {full && (canShare || (agent && agent.visibility !== "private")) && (
                <fieldset className="agent-section" disabled={readOnly || !canShare}>
                  <legend>{g.sharing}</legend>
                  <div className="agent-visibility" role="radiogroup" aria-label={g.sharing}>
                    {(["private", "shared", "organization"] as const).map((v) => (
                      <label key={v} className="agent-visibility-choice">
                        <input type="radio" name="agent-visibility" value={v} checked={draft.visibility === v} onChange={() => setVisibility(v)} />
                        <span>
                          <strong>{g.visibility[v]}</strong>
                          <span className="small muted">{g.visibilityHint[v]}</span>
                        </span>
                      </label>
                    ))}
                  </div>
                  {draft.visibility === "shared" && canShare && (
                    <div className="field">
                      <span>{g.people}</span>
                      {principals.map(({ type, items }) =>
                        items.length ? (
                          <div key={type} className="checks agent-principals">
                            {items.map((p) => (
                              <label key={p.id} className="check">
                                <input
                                  type="checkbox"
                                  checked={draft.grants.some((x) => x.principal_type === type && x.principal_id === p.id)}
                                  onChange={(e) => togglePrincipal(type, p.id, e.target.checked)}
                                />
                                {p.name}
                              </label>
                            ))}
                          </div>
                        ) : null,
                      )}
                    </div>
                  )}
                  <p className="small muted field-hint">{g.sharingNote}</p>
                </fieldset>
              )}
              {!full && (
                <button type="button" className="agent-all" onClick={() => setStage("complet")}>
                  <span>
                    <strong>{g.express.all}</strong>
                    <span className="small muted">{g.express.allHint}</span>
                  </span>
                  <IconChevron />
                </button>
              )}
            </>
          )}
        </div>

        <footer className="agent-editor-foot">
          {stage !== "besoin" && ((tried && problems.length > 0) || error) ? (
            <div className="alert alert-error small" role="alert">
              {error ?? problems.join(" ")}
            </div>
          ) : null}
          <div className="agent-editor-actions">
            {agent?.can_edit && (
              <button
                type="button"
                className="btn btn-ghost btn-danger"
                disabled={remove.isPending}
                onClick={() => window.confirm(g.confirmDelete(agent.name)) && remove.mutate()}
              >
                <IconTrash />
                {g.delete}
              </button>
            )}
            <span className="spacer" />
            {agent && (
              <button
                type="button"
                className="btn btn-ghost"
                onClick={() => {
                  if (dirty && !readOnly && !window.confirm(g.discard)) return;
                  navigate(`/?agent=${agent.id}`, { state: { fresh: Date.now() } });
                }}
              >
                {g.chat}
              </button>
            )}
            {readOnly ? (
              <button type="button" className="btn" onClick={() => requestClose(true)}>
                {g.close}
              </button>
            ) : stage === "besoin" ? (
              <>
                <button
                  type="button"
                  className="btn btn-ghost"
                  disabled={prepare.isPending}
                  onClick={() => {
                    setError(null);
                    setStage("complet");
                  }}
                >
                  {g.express.byHand}
                </button>
                <button type="submit" className="btn btn-primary" disabled={prepare.isPending}>
                  {prepare.isPending ? g.express.pending : g.express.prepare}
                </button>
              </>
            ) : (
              <>
                {stage === "relire" ? (
                  <button type="button" className="btn" onClick={() => setStage("besoin")}>
                    {g.express.again}
                  </button>
                ) : (
                  <button type="button" className="btn" onClick={() => requestClose()}>
                    {g.cancel}
                  </button>
                )}
                <button type="submit" className="btn btn-primary" disabled={save.isPending}>
                  {save.isPending ? g.saving : agent ? g.save : found ? g.express.create : g.createIt}
                </button>
              </>
            )}
          </div>
        </footer>
      </form>
    </dialog>
  );
}
