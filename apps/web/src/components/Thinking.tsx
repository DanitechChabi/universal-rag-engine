// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
import { t } from "../i18n";
import { useEffect, useId, useState } from "react";
import type { Stage } from "../progress";

const DOC_DELAY = 1800; // ms entre deux titres de documents lus

/**
 * Le R de Ragoria dessiné à la craie, trait après trait, en boucle (ADR-0080). Le point d'or fait le
 * geste de l'étape : il bat pendant la réflexion, rebondit à la reformulation, tourne autour du R
 * pendant la recherche, parcourt une ligne pendant la lecture et la trace en écrivant.
 */
function DrawnR() {
  const id = `craie-${useId().replace(/[^a-zA-Z0-9-]/g, "")}`;
  return (
    <svg
      className="thinking-r"
      viewBox="0 0 100 100"
      aria-hidden
      focusable="false"
    >
      <defs>
        <filter id={id} x="-10%" y="-10%" width="120%" height="120%">
          <feTurbulence
            type="fractalNoise"
            baseFrequency="0.9"
            numOctaves="2"
            seed="7"
            result="n"
          />
          <feDisplacementMap
            in="SourceGraphic"
            in2="n"
            scale="1.8"
            xChannelSelector="R"
            yChannelSelector="G"
            result="d"
          />
          <feTurbulence
            type="fractalNoise"
            baseFrequency="2.2"
            numOctaves="1"
            seed="3"
            result="g"
          />
          <feColorMatrix
            in="g"
            type="matrix"
            values="0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  0 0 0 -1.1 1.45"
            result="mask"
          />
          <feComposite in="d" in2="mask" operator="in" />
        </filter>
      </defs>
      <g className="thinking-r-trait" filter={`url(#${id})`}>
        <g transform="translate(14,0)">
          <path className="s" pathLength={1} d="M16,79 C15,60 17,40 15,22" />
          <path
            className="s"
            pathLength={1}
            d="M15,23 C34,18 50,26 47,38 C45,49 30,51 17,50"
          />
          <path className="s" pathLength={1} d="M28,50 C34,60 41,70 49,79" />
        </g>
        <path className="ligne" pathLength={1} d="M24,92 C40,90 60,93 80,91" />
      </g>
      <g className="orbite">
        <circle className="halo" cx="77" cy="24" r="12" />
        <circle className="point" cx="77" cy="24" r="5.5" />
      </g>
    </svg>
  );
}

/**
 * Réponse en préparation (ADR-0080) : le R qui se dessine, et sous lui la pastille qui dit l'étape
 * réellement en cours. Pendant la lecture, les documents lus défilent.
 */
export function ThinkingIndicator({ stage }: { stage: Stage }) {
  const [i, setI] = useState(0);
  const docs = stage.documents;
  const key = docs.join("\u0000");
  useEffect(() => {
    setI(0);
    if (docs.length < 2) return;
    const timer = window.setInterval(
      () => setI((n) => (n + 1) % docs.length),
      DOC_DELAY,
    );
    return () => window.clearInterval(timer);
  }, [key]);
  const doc = docs[i % Math.max(docs.length, 1)];
  return (
    <div className="thinking" data-stage={stage.kind}>
      <span className="thinking-badge" aria-hidden>
        <DrawnR />
      </span>
      <span className="thinking-pill">
        <span
          className="thinking-label"
          role="status"
          aria-live="polite"
          key={stage.label}
        >
          {stage.label}
        </span>
        {stage.countdown !== undefined && (
          <span className="thinking-count" aria-hidden>
            {t.assistant.stage.dans(stage.countdown)}
          </span>
        )}
        {doc && (
          <span className="thinking-doc" key={doc} title={doc}>
            {doc}
          </span>
        )}
      </span>
    </div>
  );
}
