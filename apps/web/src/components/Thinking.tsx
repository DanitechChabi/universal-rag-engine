import { useEffect, useState } from "react";
import type { Stage } from "../progress";
import { ThemedLogo } from "./ThemedLogo";

const DOC_DELAY = 1800; // ms entre deux titres de documents lus

/**
 * Réponse en préparation (ADR-0075) : le monogramme dans un anneau d'or qui tourne, et sous lui la
 * pastille qui dit l'étape réellement en cours. Pendant la lecture, les documents lus défilent.
 */
export function ThinkingIndicator({ stage }: { stage: Stage }) {
  const [i, setI] = useState(0);
  const docs = stage.documents;
  const key = docs.join("\u0000");
  useEffect(() => {
    setI(0);
    if (docs.length < 2) return;
    const id = window.setInterval(() => setI((n) => (n + 1) % docs.length), DOC_DELAY);
    return () => window.clearInterval(id);
  }, [key]);
  const doc = docs[i % Math.max(docs.length, 1)];
  return (
    <div className="thinking" data-stage={stage.kind}>
      <span className="thinking-badge" aria-hidden>
        <ThemedLogo className="thinking-logo" />
      </span>
      <span className="thinking-pill">
        <span className="thinking-label" role="status" aria-live="polite" key={stage.label}>
          {stage.label}
        </span>
        {doc && (
          <span className="thinking-doc" key={doc} title={doc}>
            {doc}
          </span>
        )}
      </span>
    </div>
  );
}
