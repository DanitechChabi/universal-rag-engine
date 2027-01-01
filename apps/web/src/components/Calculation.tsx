// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Le calcul refait par Ragoria (ADR-0103), sous la réponse : chaque opération, d'où vient chaque chiffre, et un champ
// pour reposer la question avec un autre nombre.
import { useState, type FormEvent } from "react";
import { askAgain, askedNumbers, type CalcLine, type CalcSummary, type CalcTerm } from "../calcul";
import { t } from "../i18n";
import { IconAlert, IconCheck } from "./icons";

const c = t.assistant.calcul;

function Term({ term, onCite }: { term: CalcTerm; onCite?: (rank: number) => void }) {
  if (term.o === "document" && term.r) {
    const rank = term.r;
    return (
      <button type="button" className="calc-num calc-num-doc" onClick={() => onCite?.(rank)} disabled={!onCite} aria-label={c.fromSource(term.t, rank)} title={c.fromDocument}>
        {term.t}
      </button>
    );
  }
  if (term.o === "inconnu")
    return (
      <span className="calc-num calc-num-unknown" title={c.unknown}>
        {term.t}
        <span className="visually-hidden"> ({c.unknown})</span>
      </span>
    );
  return <span className={term.o ? "calc-num" : "calc-sign"}>{term.t}</span>;
}

function Line({ line, last, onCite }: { line: CalcLine; last: boolean; onCite?: (rank: number) => void }) {
  return (
    <li className={`calc-line ${last ? "calc-line-last" : ""}`}>
      {line.libelle && <span className="calc-label">{line.libelle}</span>}
      <span className="calc-op">
        {line.termes.map((x, i) => (
          <Term key={i} term={x} onCite={onCite} />
        ))}
      </span>
      <span className="calc-result">
        <span className="calc-equal">= </span>
        {line.resultat}
        {line.unite && <small> {line.unite}</small>}
      </span>
      {line.etat === "corrige" && line.avant && <span className="calc-note">{c.corrected(line.avant)}</span>}
      {line.etat === "non_verifie" && <span className="calc-note calc-note-warn">{c.unread}</span>}
    </li>
  );
}

/** « Refaire avec » : les nombres de la question, modifiables sur place. */
function Again({ question, sheet, onAsk }: { question: string; sheet: CalcSummary; onAsk: (q: string) => void }) {
  const numbers = askedNumbers(question, sheet);
  const [typed, setTyped] = useState(() => numbers.map((n) => n.text));
  if (numbers.length === 0) return null;
  const next = askAgain(question, numbers, typed);
  function submit(e: FormEvent) {
    e.preventDefault();
    if (next) onAsk(next);
  }
  return (
    <form className="calc-again" onSubmit={submit}>
      <span className="calc-again-title">{c.again}</span>
      {numbers.map((n, i) => (
        <label key={n.at} className="calc-field">
          <input
            inputMode="decimal"
            autoComplete="off"
            aria-label={c.field(n.word || n.text)}
            value={typed[i]}
            style={{ width: `${Math.max(3, typed[i].length + 1)}ch` }}
            onFocus={(e) => e.target.select()}
            onChange={(e) => setTyped(typed.map((x, j) => (j === i ? e.target.value.slice(0, 16) : x)))}
          />
          {n.word}
        </label>
      ))}
      <button type="submit" className="btn btn-ghost small" disabled={!next}>
        {c.redo}
      </button>
      <p className="calc-again-hint">{c.againHint}</p>
    </form>
  );
}

export function Calculation({
  sheet,
  question,
  live = false,
  onCite,
  onAsk,
}: {
  sheet: CalcSummary;
  /** Question posée ; avec ``onAsk``, ses nombres peuvent être changés. */
  question?: string;
  /** Réponse en cours : les sources ne sont pas encore connues. */
  live?: boolean;
  onCite?: (rank: number) => void;
  onAsk?: (question: string) => void;
}) {
  const from = sheet.lignes.some((l) => l.termes.some((x) => x.o === "document"));
  const unknown = sheet.lignes.some((l) => l.termes.some((x) => x.o === "inconnu"));
  return (
    <section className="calc" aria-label={c.title}>
      <header className="calc-head">
        <h3>{c.title}</h3>
        {!live && (
          <span className={`calc-state ${sheet.verifie ? "is-ok" : "is-warn"}`}>
            {sheet.verifie ? <IconCheck /> : <IconAlert />} {sheet.verifie ? c.verified : c.toCheck}
          </span>
        )}
      </header>
      {sheet.ecart && !live && (
        <p className="calc-gap" role="note">
          {c.gap}
        </p>
      )}
      <ol className="calc-lines">
        {sheet.lignes.map((l, i) => (
          <Line key={i} line={l} last={i === sheet.lignes.length - 1} onCite={live ? undefined : onCite} />
        ))}
      </ol>
      {!live && (
        <p className="calc-legend">
          {c.how}
          {from && (
            <>
              {" "}
              <span className="calc-num-doc calc-key">{c.keyWord}</span> {c.keyDocument}
            </>
          )}
          {unknown && (
            <>
              {" "}
              <span className="calc-num-unknown calc-key">{c.keyDotted}</span> {c.keyUnknown}
            </>
          )}
        </p>
      )}
      {!live && question && onAsk && <Again question={question} sheet={sheet} onAsk={onAsk} />}
    </section>
  );
}
