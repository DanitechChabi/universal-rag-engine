import { useIsFetching, useIsMutating } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { t } from "../i18n";

/** Ouverture : le mot s'écrit à la craie, le point d'or se pose, un reflet passe (ADR-0065). */
export function PageLoader({ label = t.loading }: { label?: string }) {
  return (
    <div className="page-loader" role="status" aria-live="polite">
      <img className="only-light" src="/logo-intro.svg?v=0097" alt="" width={380} height={160} />
      <img className="only-dark" src="/logo-intro-nuit.svg?v=0097" alt="" width={380} height={160} />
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
