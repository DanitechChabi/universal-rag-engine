// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
import { useEffect, useState } from "react";
import { t } from "../i18n";

// Engagements de Ragoria présentés un par un (animation douce, barre de progression façon « stories »).
// Animations réduites : pas de défilement automatique, chaque engagement reste accessible au clic.
const DURATION_MS = 4500;

function reducedMotion(): boolean {
  try {
    return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  } catch {
    return false;
  }
}

export function LoginStory() {
  const points = t.login.points;
  const [index, setIndex] = useState(0);
  const still = reducedMotion();

  useEffect(() => {
    if (still) return;
    const timer = setTimeout(() => setIndex((i) => (i + 1) % points.length), DURATION_MS);
    return () => clearTimeout(timer);
  }, [index, still, points.length]);

  const point = points[index];
  return (
    <div className="story">
      <div className="story-bars" role="tablist" aria-label={t.login.storyLabel}>
        {points.map((p, i) => (
          <button
            key={p.title}
            type="button"
            role="tab"
            aria-selected={i === index}
            aria-label={p.title}
            className={`story-bar ${i < index ? "done" : ""} ${i === index ? "active" : ""}`}
            style={{ animationDuration: `${DURATION_MS}ms` }}
            onClick={() => setIndex(i)}
          >
            <span />
          </button>
        ))}
      </div>
      <div className="story-item" key={index} role="tabpanel" aria-live="polite">
        <span className="story-step">
          {String(index + 1).padStart(2, "0")} / {String(points.length).padStart(2, "0")}
        </span>
        <strong>{point.title}</strong>
        <p>{point.text}</p>
      </div>
    </div>
  );
}
