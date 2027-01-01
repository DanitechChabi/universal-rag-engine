// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
import { PageHead } from "../components/PageHead";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useRef, useState } from "react";
import { api, ApiError, del, post, put } from "../api";
import { formatDate } from "../components/ui";
import { t } from "../i18n";

// Renommage assisté (ADR-0040) : Ragoria propose, l'utilisateur autorise.

const m = t.renaming;

type FieldDef = {
  name: string;
  kind: "date" | "list" | "text";
  description?: string;
  values?: string[];
  date_format?: string;
  max_length?: number;
  default?: string | null;
};
type RuleDef = { template: string; fields: FieldDef[]; word_separator?: string; case?: string; max_length?: number };
type Rule = { id: string; name: string; definition: RuleDef; is_default: boolean };
export type RenameSource = Source;
type Source = { id: string; name: string; kind: string; rename_enabled: boolean; naming_rule_id: string | null; documents: number };
type FieldValue = { name: string; value: string | null; evidence: string | null; status: string; reason: string };
type Proposal = {
  id: string;
  old_name: string;
  proposed_name: string | null;
  final_name: string | null;
  fields: FieldValue[];
  status: string;
  detail: string | null;
};
type Batch = { id: string; source_id: string; rule: { name: string; template: string }; proposals: Proposal[] };
type Notice = { tone: "ok" | "error" | "warn"; text: string } | null;

const message = (e: unknown) => (e instanceof ApiError ? e.message : e instanceof Error ? e.message : t.errors.generic);
const DECIDABLE = new Set(["proposed", "incomplete", "stale", "failed", "unchanged"]);

export function Renaming() {
  const [notice, setNotice] = useState<Notice>(null);
  const rules = useQuery({ queryKey: ["naming-rules"], queryFn: () => api<{ items: Rule[] }>("/admin/naming-rules") });
  const sources = useQuery({ queryKey: ["sources"], queryFn: () => api<{ items: Source[] }>("/sources") });
  const local = (sources.data?.items ?? []).filter((s) => s.kind === "local_files");
  return (
    <div className="page">
      <PageHead title={m.title} intro={m.intro} />
      {notice && (
        <div className={`alert alert-${notice.tone}`} role="status">
          {notice.text}
        </div>
      )}
      <Rules rules={rules.data?.items ?? []} onNotice={setNotice} />
      <SourcesCard sources={local} rules={rules.data?.items ?? []} onNotice={setNotice} />
      <Proposals sources={local.filter((s) => s.rename_enabled)} onNotice={setNotice} />
    </div>
  );
}

// ------------------------------------------------------------------ règles

function placeholders(template: string): string[] {
  return [...template.matchAll(/\{([a-z][a-z0-9_]{0,31})\}/g)].map((x) => x[1]);
}

function Rules({ rules, onNotice }: { rules: Rule[]; onNotice: (n: Notice) => void }) {
  const [editing, setEditing] = useState<Rule | "new" | null>(null);
  const qc = useQueryClient();
  async function remove(r: Rule) {
    if (!window.confirm(m.confirmRemove(r.name))) return;
    try {
      await del(`/admin/naming-rules/${r.id}`);
      void qc.invalidateQueries({ queryKey: ["naming-rules"] });
    } catch (e) {
      onNotice({ tone: "error", text: message(e) });
    }
  }
  return (
    <section className="card section">
      <div className="section-head">
        <div>
          <h2>{m.rules}</h2>
          <p className="muted small">{m.rulesIntro}</p>
        </div>
        {editing === null && (
          <button className="btn btn-primary" type="button" onClick={() => setEditing("new")}>
            {m.addRule}
          </button>
        )}
      </div>
      {editing !== null && (
        <RuleForm
          rule={editing === "new" ? null : editing}
          onDone={(text) => {
            setEditing(null);
            if (text) onNotice({ tone: "ok", text });
            void qc.invalidateQueries({ queryKey: ["naming-rules"] });
          }}
        />
      )}
      {rules.length === 0 && editing === null && <p className="muted">{m.noRule}</p>}
      <ul className="plain-list">
        {rules.map((r) => (
          <li key={r.id} className="rule-row">
            <div>
              <strong>{r.name}</strong> {r.is_default && <span className="badge badge-accent">{m.defaultBadge}</span>}
              <div className="mono small">{r.definition.template}</div>
            </div>
            <div className="row-actions">
              <button className="btn btn-ghost small" type="button" onClick={() => setEditing(r)}>
                {m.edit}
              </button>
              <button className="btn btn-ghost small" type="button" onClick={() => void remove(r)}>
                {m.remove}
              </button>
            </div>
          </li>
        ))}
      </ul>
    </section>
  );
}

function RuleForm({ rule, onDone }: { rule: Rule | null; onDone: (text: string | null) => void }) {
  const [name, setName] = useState(rule?.name ?? "");
  const [template, setTemplate] = useState(rule?.definition.template ?? "{date}_{type}_{objet}");
  const [separator, setSeparator] = useState(rule?.definition.word_separator ?? "-");
  const [casing, setCasing] = useState(rule?.definition.case ?? "keep");
  const [maxLength, setMaxLength] = useState(rule?.definition.max_length ?? 120);
  const [isDefault, setIsDefault] = useState(rule?.is_default ?? true);
  const [defs, setDefs] = useState<Record<string, FieldDef>>(
    Object.fromEntries((rule?.definition.fields ?? []).map((f) => [f.name, f])),
  );
  const [error, setError] = useState<string | null>(null);
  const names = placeholders(template);
  const field = (n: string): FieldDef => defs[n] ?? { name: n, kind: n.includes("date") ? "date" : "text" };
  const patch = (n: string, p: Partial<FieldDef>) => setDefs((d) => ({ ...d, [n]: { ...field(n), ...p } }));

  async function save(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    const definition: RuleDef = {
      template,
      word_separator: separator,
      case: casing,
      max_length: maxLength,
      fields: names.map((n) => {
        const f = field(n);
        return {
          name: n,
          kind: f.kind,
          description: f.description ?? "",
          values: f.kind === "list" ? (f.values ?? []) : [],
          date_format: f.date_format ?? "AAAA-MM-JJ",
          max_length: f.max_length ?? 40,
          default: f.default || null,
        };
      }),
    };
    try {
      const body = { name, definition, is_default: isDefault };
      if (rule) await put(`/admin/naming-rules/${rule.id}`, body);
      else await post("/admin/naming-rules", body);
      onDone(m.saved);
    } catch (err) {
      setError(message(err));
    }
  }

  return (
    <form className="rule-form" onSubmit={(e) => void save(e)}>
      <div className="form-grid">
        <div className="field">
          <label htmlFor="rn-name">{m.ruleName}</label>
          <input className="input" id="rn-name" required value={name} onChange={(e) => setName(e.target.value)} />
        </div>
        <div className="field">
          <label htmlFor="rn-template">{m.template}</label>
          <input className="input mono" id="rn-template" required value={template} onChange={(e) => setTemplate(e.target.value)} />
        </div>
        <div className="field">
          <label htmlFor="rn-sep">{m.separator}</label>
          <select className="input" id="rn-sep" value={separator} onChange={(e) => setSeparator(e.target.value)}>
            {Object.entries(m.separators).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </select>
        </div>
        <div className="field">
          <label htmlFor="rn-case">{m.case}</label>
          <select className="input" id="rn-case" value={casing} onChange={(e) => setCasing(e.target.value)}>
            {Object.entries(m.cases).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </select>
        </div>
        <div className="field">
          <label htmlFor="rn-max">{m.maxLength}</label>
          <input className="input input-num" id="rn-max" type="number" min={10} max={200} value={maxLength} onChange={(e) => setMaxLength(Number(e.target.value))} />
        </div>
        <label className="check">
          <input type="checkbox" checked={isDefault} onChange={(e) => setIsDefault(e.target.checked)} /> {m.isDefault}
        </label>
      </div>
      <h3>{m.fields}</h3>
      {names.length === 0 && <p className="muted small">{m.fieldsHint}</p>}
      {names.map((n) => {
        const f = field(n);
        return (
          <fieldset key={n} className="field-def">
            <legend className="mono">{`{${n}}`}</legend>
            <div className="form-grid">
              <div className="field">
                <label htmlFor={`rf-kind-${n}`}>{m.kind}</label>
                <select className="input" id={`rf-kind-${n}`} value={f.kind} onChange={(e) => patch(n, { kind: e.target.value as FieldDef["kind"] })}>
                  {Object.entries(m.kinds).map(([k, v]) => (
                    <option key={k} value={k}>
                      {v}
                    </option>
                  ))}
                </select>
              </div>
              <div className="field">
                <label htmlFor={`rf-desc-${n}`}>{m.description}</label>
                <input className="input" id={`rf-desc-${n}`} value={f.description ?? ""} onChange={(e) => patch(n, { description: e.target.value })} />
              </div>
              {f.kind === "list" && (
                <div className="field">
                  <label htmlFor={`rf-values-${n}`}>{m.values}</label>
                  <input
                    className="input"
                    id={`rf-values-${n}`}
                    value={(f.values ?? []).join(", ")}
                    onChange={(e) => patch(n, { values: e.target.value.split(",").map((v) => v.trim()).filter(Boolean) })}
                  />
                </div>
              )}
              {f.kind === "date" && (
                <div className="field">
                  <label htmlFor={`rf-format-${n}`}>{m.dateFormat}</label>
                  <select className="input" id={`rf-format-${n}`} value={f.date_format ?? "AAAA-MM-JJ"} onChange={(e) => patch(n, { date_format: e.target.value })}>
                    {["AAAA-MM-JJ", "AAAAMMJJ", "JJ-MM-AAAA", "AAAA-MM", "AAAA"].map((x) => (
                      <option key={x}>{x}</option>
                    ))}
                  </select>
                </div>
              )}
              {f.kind === "text" && (
                <div className="field">
                  <label htmlFor={`rf-max-${n}`}>{m.fieldMax}</label>
                  <input className="input input-num" id={`rf-max-${n}`} type="number" min={2} max={120} value={f.max_length ?? 40} onChange={(e) => patch(n, { max_length: Number(e.target.value) })} />
                </div>
              )}
              <div className="field">
                <label htmlFor={`rf-def-${n}`}>{m.fallback}</label>
                <input className="input" id={`rf-def-${n}`} value={f.default ?? ""} onChange={(e) => patch(n, { default: e.target.value })} />
              </div>
            </div>
          </fieldset>
        );
      })}
      {error && (
        <div className="alert alert-error" role="alert">
          {error}
        </div>
      )}
      <div className="row-actions start">
        <button className="btn btn-primary" type="submit">
          {m.save}
        </button>
        <button className="btn btn-ghost" type="button" onClick={() => onDone(null)}>
          {m.cancel}
        </button>
      </div>
    </form>
  );
}

// ------------------------------------------------------------------ verrou par dossier

function SourcesCard({ sources, rules, onNotice }: { sources: Source[]; rules: Rule[]; onNotice: (n: Notice) => void }) {
  const qc = useQueryClient();
  async function update(src: Source, enabled: boolean, ruleId: string | null) {
    try {
      await put(`/admin/sources/${src.id}/renaming`, { enabled, rule_id: ruleId });
      void qc.invalidateQueries({ queryKey: ["sources"] });
    } catch (e) {
      onNotice({ tone: "error", text: message(e) });
    }
  }
  return (
    <section className="card section">
      <h2>{m.sources}</h2>
      <p className="muted small">{m.sourcesIntro}</p>
      {sources.length === 0 ? (
        <p className="muted">{m.noSource}</p>
      ) : (
        <div className="table-wrap">
          <table className="table">
          <thead>
            <tr>
              <th>{m.source}</th>
              <th>{m.allow}</th>
              <th>{m.rule}</th>
            </tr>
          </thead>
          <tbody>
            {sources.map((src) => (
              <tr key={src.id}>
                <td>
                  <strong>{src.name}</strong>
                </td>
                <td>
                  <label className="check">
                    <input
                      type="checkbox"
                      aria-label={`${m.allow} : ${src.name}`}
                      checked={src.rename_enabled}
                      onChange={(e) => void update(src, e.target.checked, src.naming_rule_id)}
                    />
                  </label>
                </td>
                <td>
                  <select
                    className="input input-sm"
                    aria-label={`${m.rule} : ${src.name}`}
                    value={src.naming_rule_id ?? ""}
                    onChange={(e) => void update(src, src.rename_enabled, e.target.value || null)}
                  >
                    <option value="">{m.orgDefault}</option>
                    {rules.map((r) => (
                      <option key={r.id} value={r.id}>
                        {r.name}
                      </option>
                    ))}
                  </select>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        </div>
      )}
    </section>
  );
}

// ------------------------------------------------------------------ propositions et autorisation

/**
 * Propositions et autorisations. Réutilisé par « Mes documents » (ADR-0040, point 6) : `single` masque
 * le choix de la source, `onChanged` signale un renommage appliqué ou annulé.
 */
export function Proposals({
  sources,
  onNotice,
  single = false,
  onChanged,
}: {
  sources: Source[];
  onNotice: (n: Notice) => void;
  single?: boolean;
  onChanged?: () => void;
}) {
  const [sourceId, setSourceId] = useState("");
  const [count, setCount] = useState(20);
  const [batch, setBatch] = useState<Batch | null>(null);
  const [names, setNames] = useState<Record<string, string>>({});
  const [progress, setProgress] = useState<[number, number] | null>(null);
  const [asking, setAsking] = useState<{ id: string; old: string; name: string }[] | null>(null);
  const source = sources.find((s) => s.id === sourceId) ?? sources[0];
  const history = useQuery({
    queryKey: ["renaming-batches", source?.id],
    queryFn: () => api<{ items: { id: string; created_at: string; applied: number; total: number }[] }>(`/renaming/batches?source_id=${source!.id}`),
    enabled: !!source,
  });

  function show(b: Batch) {
    setBatch(b);
    setNames(Object.fromEntries(b.proposals.map((p) => [p.id, p.final_name ?? p.proposed_name ?? p.old_name])));
  }

  async function prepare() {
    if (!source) return;
    onNotice(null);
    try {
      const b = await post<Batch>("/renaming/batches", { source_id: source.id, limit: count });
      show(b);
      const proposals = [...b.proposals];
      setProgress([0, proposals.length]);
      for (let i = 0; i < proposals.length; i++) {
        try {
          proposals[i] = await post<Proposal>(`/renaming/proposals/${proposals[i].id}/propose`);
        } catch (e) {
          onNotice({ tone: "error", text: `${proposals[i].old_name} : ${message(e)}` });
        }
        setProgress([i + 1, proposals.length]);
        show({ ...b, proposals: [...proposals] });
      }
    } catch (e) {
      onNotice({ tone: "error", text: message(e) });
    } finally {
      setProgress(null);
      void history.refetch();
    }
  }

  async function reload(id: string) {
    show(await api<Batch>(`/renaming/batches/${id}`));
  }

  async function decide(decisions: { proposal_id: string; action: "approve" | "refuse"; name?: string }[]) {
    if (!batch) return;
    try {
      const r = await post<{ applied: number; results: { status: string; detail: string }[] }>(
        `/renaming/batches/${batch.id}/decisions`,
        { decisions },
      );
      const problems = r.results.filter((x) => x.detail && x.status !== "applied").map((x) => x.detail);
      onNotice(problems.length ? { tone: "warn", text: [m.applied(r.applied), ...problems].join(" ") } : { tone: "ok", text: m.applied(r.applied) });
      await reload(batch.id);
      void history.refetch();
      onChanged?.();
    } catch (e) {
      onNotice({ tone: "error", text: message(e) });
    }
  }

  async function revert() {
    if (!batch || !window.confirm(m.confirmRevert)) return;
    try {
      const r = await post<{ reverted: number }>(`/renaming/batches/${batch.id}/revert`);
      onNotice({ tone: "ok", text: m.reverted(r.reverted) });
      await reload(batch.id);
      onChanged?.();
    } catch (e) {
      onNotice({ tone: "error", text: message(e) });
    }
  }

  const pending = useMemo(
    () => (batch?.proposals ?? []).filter((p) => p.status === "proposed").map((p) => ({ id: p.id, old: p.old_name, name: names[p.id] ?? "" })),
    [batch, names],
  );

  return (
    <section className="card section">
      <h2>{m.propose}</h2>
      {sources.length === 0 ? (
        <p className="muted">{m.noEnabled}</p>
      ) : (
        <div className="form-grid">
          <div className="field" hidden={single}>
            <label htmlFor="rp-source">{m.source}</label>
            <select className="input" id="rp-source" value={source?.id ?? ""} onChange={(e) => { setSourceId(e.target.value); setBatch(null); }}>
              {sources.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}
                </option>
              ))}
            </select>
          </div>
          <div className="field">
            <label htmlFor="rp-count">{m.count}</label>
            <input className="input input-num" id="rp-count" type="number" min={1} max={100} value={count} onChange={(e) => setCount(Number(e.target.value))} />
          </div>
          {(history.data?.items.length ?? 0) > 0 && (
            <div className="field">
              <label htmlFor="rp-history">{m.previous}</label>
              <select className="input" id="rp-history" value={batch?.id ?? ""} onChange={(e) => e.target.value && void reload(e.target.value)}>
                <option value="" />
                {history.data!.items.map((h) => (
                  <option key={h.id} value={h.id}>
                    {m.batchLabel(formatDate(h.created_at, true), h.applied, h.total)}
                  </option>
                ))}
              </select>
            </div>
          )}
          <div className="field">
            <span>&nbsp;</span>
            <button className="btn btn-primary" type="button" disabled={progress !== null} onClick={() => void prepare()}>
              {m.prepare}
            </button>
          </div>
        </div>
      )}
      {progress && (
        <p className="muted small" role="status">
          {m.progress(progress[0], progress[1])}
        </p>
      )}
      {batch && (
        <>
          <div className="row-actions start batch-actions">
            <button className="btn btn-primary" type="button" disabled={pending.length === 0 || progress !== null} onClick={() => setAsking(pending)}>
              {m.approveAll(pending.length)}
            </button>
            {batch.proposals.some((p) => p.status === "applied") && (
              <button className="btn" type="button" onClick={() => void revert()}>
                {m.revert}
              </button>
            )}
          </div>
          <div className="table-wrap">
            <table className="table renaming-table">
              <thead>
                <tr>
                  <th>{m.current}</th>
                  <th>{m.proposed}</th>
                  <th>{m.why}</th>
                  <th>{m.statusLabel}</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {batch.proposals.map((p) => {
                  const open = DECIDABLE.has(p.status);
                  return (
                    <tr key={p.id} data-status={p.status}>
                      <td className="mono small">{p.old_name}</td>
                      <td>
                        {open ? (
                          <input
                            className="input input-sm mono"
                            aria-label={`${m.proposed} : ${p.old_name}`}
                            value={names[p.id] ?? ""}
                            onChange={(e) => setNames((n) => ({ ...n, [p.id]: e.target.value }))}
                          />
                        ) : (
                          <span className="mono small">{p.final_name ?? p.proposed_name ?? "—"}</span>
                        )}
                      </td>
                      <td className="small">
                        {p.fields.length > 0 && (
                          <details>
                            <summary>{p.fields.filter((f) => f.status === "found").length} / {p.fields.length}</summary>
                            <ul className="plain-list">
                              {p.fields.map((f) => (
                                <li key={f.name}>
                                  <strong>{f.name}</strong> :{" "}
                                  {f.status === "found" ? (
                                    <>
                                      {f.value} — <q>{f.evidence}</q>
                                    </>
                                  ) : f.status === "default" ? (
                                    <>
                                      {f.value} ({m.fromDefault})
                                    </>
                                  ) : (
                                    <span className="muted">
                                      {m.missing} ({f.reason})
                                    </span>
                                  )}
                                </li>
                              ))}
                            </ul>
                          </details>
                        )}
                        {p.detail && <div className="muted">{p.detail}</div>}
                      </td>
                      <td>
                        <span className={`badge ${p.status === "applied" ? "badge-ok" : p.status === "proposed" ? "badge-accent" : ["failed", "stale", "incomplete"].includes(p.status) ? "badge-warn" : ""}`}>
                          {m.statuses[p.status] ?? p.status}
                        </span>
                      </td>
                      <td>
                        {open && (
                          <div className="row-actions">
                            <button
                              className="btn small"
                              type="button"
                              disabled={!names[p.id] || names[p.id] === p.old_name}
                              onClick={() => setAsking([{ id: p.id, old: p.old_name, name: names[p.id] }])}
                            >
                              {m.approve}
                            </button>
                            <button className="btn btn-ghost small" type="button" onClick={() => void decide([{ proposal_id: p.id, action: "refuse" }])}>
                              {m.refuse}
                            </button>
                          </div>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </>
      )}
      {asking && source && (
        <Permission
          items={asking}
          source={source.name}
          onAnswer={(yes) => {
            const items = asking;
            setAsking(null);
            if (yes) void decide(items.map((i) => ({ proposal_id: i.id, action: "approve", name: i.name })));
          }}
        />
      )}
    </section>
  );
}

/** Demande d'autorisation, sur le modèle d'un assistant de code : la liste exacte de ce qui sera fait. */
function Permission({ items, source, onAnswer }: { items: { old: string; name: string }[]; source: string; onAnswer: (yes: boolean) => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    ref.current?.showModal?.();
  }, []);
  return (
    <dialog ref={ref} className="permission" aria-labelledby="perm-title" onCancel={() => onAnswer(false)}>
      <h2 id="perm-title">{m.askTitle}</h2>
      <p>{m.ask(items.length, source)}</p>
      <ul className="permission-list">
        {items.map((i) => (
          <li key={i.old}>
            <span className="mono small">{i.old}</span>
            <span aria-hidden="true"> → </span>
            <strong className="mono small">{i.name}</strong>
          </li>
        ))}
      </ul>
      <p className="muted small">{m.askNote}</p>
      <div className="row-actions">
        <button className="btn" type="button" onClick={() => onAnswer(false)}>
          {m.deny}
        </button>
        <button className="btn btn-primary" type="button" autoFocus onClick={() => onAnswer(true)}>
          {m.authorize}
        </button>
      </div>
    </dialog>
  );
}
