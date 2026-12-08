import { useIsFetching, useIsMutating } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { t } from "../i18n";

/** Ouverture : le logo s'écrit à la craie, la lampe s'allume, le A écrase la feuille (ADR-0034). */
export function PageLoader({ label = t.loading }: { label?: string }) {
  return (
    <div className="page-loader" role="status" aria-live="polite">
      <img src="/logo-intro.svg" alt="" width={340} height={214} />
      <span className="page-loader-label">{label}</span>
    </div>
  );
}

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
