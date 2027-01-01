// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
import { useIsFetching, useIsMutating } from "@tanstack/react-query";
import { useEffect, useState } from "react";

/** Fine ligne de lumière en haut de l'écran pendant les chargements (affichée après 150 ms seulement). */
export function TopProgress() {
  const busy = useIsFetching() + useIsMutating() > 0;
  const [shown, setShown] = useState(false);
  useEffect(() => {
    if (!busy) {
      setShown(false);
      return;
    }
    const id = window.setTimeout(() => setShown(true), 150);
    return () => window.clearTimeout(id);
  }, [busy]);
  return <div className={`top-progress ${shown ? "on" : ""}`} aria-hidden />;
}

/** Réponse en préparation : lignes de craie qui se dessinent avant le premier mot. */
export function AnswerSkeleton() {
  return (
    <div className="answer-skeleton" aria-hidden>
      <span style={{ width: "92%" }} />
      <span style={{ width: "78%" }} />
      <span style={{ width: "54%" }} />
    </div>
  );
}
