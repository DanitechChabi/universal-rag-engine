// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
/** Monogramme transparent : encre sur thème clair, craie sur thème sombre (ADR-0034). */
export function ThemedLogo({ className, thinking = false }: { className?: string; thinking?: boolean }) {
  const kind = thinking ? "logo-think" : "logo";
  return (
    <>
      <img className={`${className ?? ""} only-light`} src={`/${kind}-encre.svg`} alt="" data-logo={kind} />
      <img className={`${className ?? ""} only-dark`} src={`/${kind}-clair.svg`} alt="" data-logo={kind} />
    </>
  );
}

/** Le nom « Ragoria » (accueil, barre latérale, en-tête) : encre sur clair, craie sur sombre. */
export function BrandWordmark({ alt, className = "brand-wordmark" }: { alt: string; className?: string }) {
  return (
    <>
      <img className={`${className} only-light`} src="/wordmark-encre.svg" alt={alt} width={132} height={39} />
      <img className={`${className} only-dark`} src="/wordmark.svg" alt={alt} width={132} height={39} />
    </>
  );
}
