// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// IA pour le code (ADR-0100) : une IA écrit les scripts et les sites, les autres réponses gardent la leur.
// Sans choix, rien ne change : l'IA habituelle s'en charge.
import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { put } from "../api";
import { t } from "../i18n";
import { Account } from "./AiChoice";
import { IconCode } from "./icons";

const k = t.codeAi;

export type CodeModel = { id: string; name: string; provider: string; locality: string; reserve: boolean; account: boolean; usable: boolean };

export function CodeAi({
  current,
  models,
  external,
  onChange,
}: {
  current: CodeModel | null;
  models: { id: string; name: string; provider: string }[];
  /** Les questions peuvent partir vers une IA en ligne : un compte peut être relié. */
  external: boolean;
  onChange: () => void;
}) {
  const [notice, setNotice] = useState<string | null>(null);
  const save = useMutation({
    mutationFn: (body: { id: string | null; reserve: boolean }) => put("/admin/ai/code-model", body),
    onSuccess: () => {
      setNotice(k.changed);
      onChange();
    },
  });
  const own = current?.account ? current : null;
  return (
    <section id="reglage-ia-code" className="card card-pad stack" aria-labelledby="code-ai-title">
      <h2 id="code-ai-title">
        <IconCode /> {k.title}
      </h2>
      <p className="small muted">{k.intro}</p>
      {!own && (
        <>
          <div className="field">
            <label htmlFor="code-ai">{k.label}</label>
            <select
              id="code-ai"
              className="input"
              value={current?.id ?? ""}
              disabled={save.isPending}
              onChange={(e) => save.mutate({ id: e.target.value || null, reserve: false })}
            >
              <option value="">{k.usual}</option>
              {models.map((x) => (
                <option key={x.id} value={x.id}>
                  {x.name} ({x.provider})
                </option>
              ))}
            </select>
          </div>
          {current && models.length > 1 && (
            <label className="check">
              <input
                type="checkbox"
                checked={current.reserve}
                disabled={save.isPending}
                onChange={(e) => save.mutate({ id: current.id, reserve: e.currentTarget.checked })}
              />
              <span>
                {k.reserve}. <span className="small muted">{k.reserveHint}</span>
              </span>
            </label>
          )}
        </>
      )}
      {external || own ? (
        <Account
          usage="code"
          account={own && { provider: own.provider, model: own.name }}
          onSaved={(text) => {
            setNotice(text ?? k.changed);
            onChange();
          }}
        />
      ) : (
        <p className="small muted">{k.closed}</p>
      )}
      {current && !current.usable && <p className="alert alert-warn small">{k.unavailable}</p>}
      {save.error && (
        <div className="alert alert-error small" role="alert">
          {save.error.message}
        </div>
      )}
      {notice && (
        <p className="small muted" role="status">
          {notice}
        </p>
      )}
    </section>
  );
}
