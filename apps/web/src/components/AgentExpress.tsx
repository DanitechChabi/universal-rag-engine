// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Un agent préparé à partir d'une phrase (ADR-0104) : la question posée à la personne, puis ce que Ragoria a trouvé
// dans ses documents. Rien n'est enregistré avant « Créer et essayer ».
import { useEffect, useRef } from "react";
import { listing, NEED, provenStarters, type AgentDraft, type PreparedAgent } from "../agents";
import { t } from "../i18n";
import { french, plainSpaces } from "../typography";
import { AnswerSkeleton } from "./Loaders";
import { IconDocuments, IconSearch, IconX } from "./icons";

const e = t.agents.express;

export function NeedStep({
  need,
  onChange,
  onPrepare,
  pending,
  short,
  error,
}: {
  need: string;
  onChange: (value: string) => void;
  onPrepare: () => void;
  pending: boolean;
  short: boolean;
  error: string | null;
}) {
  if (pending)
    return (
      <div className="agent-need" role="status">
        <blockquote className="agent-need-said">{need.trim()}</blockquote>
        <p className="muted">{e.preparing}</p>
        <AnswerSkeleton />
      </div>
    );
  return (
    <div className="agent-need">
      <label className="field">
        <span className="agent-need-title">{e.question}</span>
        <span className="small muted field-hint" id="agent-need-hint">
          {e.hint}
        </span>
        <textarea
          className="input"
          rows={3}
          value={need}
          maxLength={NEED.max}
          placeholder={e.placeholder}
          aria-describedby="agent-need-hint"
          aria-invalid={short}
          autoFocus
          onChange={(x) => onChange(x.target.value)}
          onKeyDown={(x) => {
            if (x.key !== "Enter" || x.shiftKey || x.nativeEvent.isComposing) return;
            x.preventDefault();
            onPrepare();
          }}
        />
      </label>
      {(short || error) && (
        <div className="alert alert-error small" role="alert">
          {error ?? e.short}
        </div>
      )}
      <div className="agent-ideas">
        <span className="small muted">{e.examples}</span>
        {e.ideas.map((idea) => (
          <button key={idea} type="button" className="agent-idea" onClick={() => onChange(plainSpaces(idea))}>
            {idea}
          </button>
        ))}
      </div>
    </div>
  );
}

/** Ce que les documents savent déjà, et ce qui leur manque. */
export function Findings({ draft, found, onDrop }: { draft: AgentDraft; found: PreparedAgent; onDrop: (question: string) => void }) {
  const title = useRef<HTMLHeadingElement>(null);
  useEffect(() => title.current?.focus({ preventScroll: true }), []);
  const proofs = provenStarters(draft, found);
  return (
    <section className="agent-findings">
      {!found.by_ai && <p className="alert alert-warn small">{e.noAi}</p>}
      {proofs.length > 0 && (
        <>
          <h3 ref={title} tabIndex={-1}>
            {e.proofs}
          </h3>
          <ul>
            {proofs.map((x, i) => (
              <li key={x.question} style={{ animationDelay: `${i * 60}ms` }}>
                <span className="agent-proof">
                  <strong>{french(x.question)}</strong>
                  <span className="agent-proof-doc">
                    <IconDocuments /> {e.inDocument(x.title)}
                  </span>
                </span>
                <button type="button" className="icon-btn" aria-label={e.drop(x.question)} title={e.drop(x.question)} onClick={() => onDrop(x.question)}>
                  <IconX />
                </button>
              </li>
            ))}
          </ul>
        </>
      )}
      {found.by_ai && found.proofs.length === 0 && <p className="alert alert-info small">{e.noProof}</p>}
      {found.missing.length > 0 && (
        <p className="agent-missing small">
          <IconSearch />
          <span>{e.missing(listing(found.missing))}</span>
        </p>
      )}
    </section>
  );
}
