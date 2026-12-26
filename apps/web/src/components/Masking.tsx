// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Données personnelles masquées avant l'IA en ligne (ADR-0117) : la ligne sous une réponse, et le réglage avec son essai.
import { useMutation } from "@tanstack/react-query";
import { Fragment, useState } from "react";
import { post, put } from "../api";
import { t } from "../i18n";
import { french } from "../typography";
import { IconChevron, IconShield } from "./icons";

const m = t.masquage;

export type MaskCounts = Partial<Record<MaskKind, number>>;
export type MaskKind = "personne" | "courriel" | "telephone" | "compte" | "identite" | "naissance" | "adresse" | "terme";
/** ``donnees`` : seulement pour la réponse qui vient d'arriver ; Ragoria n'enregistre que des nombres. */
export type MaskReport = { nombre: MaskCounts; donnees?: { nature: MaskKind; valeur: string; repere: string }[] };

/** « 2 personnes, 1 téléphone » */
export function maskSummary(counts: MaskCounts): string {
  return (Object.keys(m.kinds) as MaskKind[])
    .filter((k) => counts[k])
    .map((k) => m.kinds[k](counts[k]!))
    .join(", ");
}

export function MaskedNote({ report }: { report: MaskReport }) {
  const said = maskSummary(report.nombre);
  if (!said) return null;
  const line = (
    <>
      <IconShield />
      <span>
        {m.hidden} <strong>{said}</strong>
      </span>
    </>
  );
  if (!report.donnees?.length) return <p className="masked-note">{line}</p>;
  return (
    <details className="masked-note">
      <summary>
        {line}
        <IconChevron />
      </summary>
      <p className="small muted">{m.howShort}</p>
      <dl>
        {report.donnees.map((x) => (
          <div key={x.repere + x.valeur}>
            <dt>{x.valeur}</dt>
            <dd>
              <code>{x.repere}</code>
            </dd>
          </div>
        ))}
      </dl>
    </details>
  );
}

type Preview = { text: string; counts: MaskCounts; items: { kind: MaskKind; value: string; mark: string }[] };

export function MaskingSettings({ current, onSaved, onError }: {
  current: { enabled: boolean; terms: string[] };
  onSaved: (text: string) => void;
  onError: (text: string) => void;
}) {
  const [terms, setTerms] = useState(current.terms.join("\n"));
  const [tried, setTried] = useState("");
  const save = useMutation({
    mutationFn: (enabled: boolean) =>
      put("/admin/ai/masking", { enabled, terms: terms.split("\n").map((x) => x.trim()).filter(Boolean) }),
    onSuccess: (_, enabled) => onSaved(m.saved(enabled)),
    onError: (e: Error) => onError(e.message),
  });
  const attempt = useMutation({ mutationFn: () => post<Preview>("/admin/ai/masking/preview", { text: tried }), onError: (e: Error) => onError(e.message) });
  const changed = terms.trim() !== current.terms.join("\n");
  return (
    <section id="reglage-donnees-masquees" className="card card-pad stack" aria-labelledby="masking-title">
      <h2 id="masking-title">
        <IconShield /> {m.title}
      </h2>
      <p className="small muted">{m.intro}</p>
      <label className="check">
        <input type="checkbox" checked={current.enabled} disabled={save.isPending} onChange={(e) => save.mutate(e.currentTarget.checked)} />
        {m.enable}
      </label>
      <label className="stack masking-field">
        <span>{m.terms}</span>
        <textarea rows={3} value={terms} placeholder={m.termsExample} onChange={(e) => setTerms(e.target.value)} />
        <span className="small muted">{m.termsHint}</span>
      </label>
      {changed && (
        <div>
          <button type="button" className="btn btn-primary" disabled={save.isPending} onClick={() => save.mutate(current.enabled)}>
            {m.saveTerms}
          </button>
        </div>
      )}
      <details className="masking-try">
        <summary>
          {m.tryTitle}
          <IconChevron />
        </summary>
        <form
          className="stack"
          onSubmit={(e) => {
            e.preventDefault();
            if (tried.trim()) attempt.mutate();
          }}
        >
          <label className="stack masking-field">
            <span className="small muted">{m.tryHint}</span>
            <textarea rows={4} maxLength={20000} value={tried} placeholder={m.tryExample} aria-label={m.tryTitle} onChange={(e) => setTried(e.target.value)} />
          </label>
          <div>
            <button type="submit" className="btn" disabled={!tried.trim() || attempt.isPending}>
              {m.tryButton}
            </button>
          </div>
        </form>
        {attempt.data && (
          <div className="masking-result" role="status">
            <strong>{attempt.data.items.length ? m.trySees : m.tryNothing}</strong>
            <p>
              <Marked preview={attempt.data} />
            </p>
            {!!attempt.data.items.length && <p className="small muted">{maskSummary(attempt.data.counts)}</p>}
          </div>
        )}
      </details>
      <p className="small muted">{m.limits}</p>
    </section>
  );
}

/** Le texte reçu par l'IA, chaque repère en évidence avec, au survol, la valeur qu'il remplace. */
function Marked({ preview }: { preview: Preview }) {
  const values = new Map(preview.items.map((x) => [x.mark, x.value]));
  const text = french(preview.text).replace(/(\d) (?=\d{3}(?!\d)|FCFA|€)/g, "$1\u00a0"); // un montant ne se coupe pas
  return text.split(/\b([A-Z]+_\d+[A-Z]?)\b/).map((part, i) =>
    values.has(part) ? (
      <mark key={i} title={values.get(part)}>
        {part}
      </mark>
    ) : (
      <Fragment key={i}>{part}</Fragment>
    ),
  );
}
