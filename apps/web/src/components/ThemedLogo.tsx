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

/** « Ragoria » écrit à la craie, trait après trait, en boucle (accueil de l'assistant). */
export function ChalkWordmark({ className }: { className?: string }) {
  return (
    <>
      {/* Animations réduites sur l'appareil : le nom est écrit d'emblée, sans tracé. */}
      <picture className="only-light">
        <source media="(prefers-reduced-motion: reduce)" srcSet="/wordmark-encre.svg" />
        <img className={className} src="/wordmark-trace-encre.svg" alt="Ragoria" width={340} height={100} />
      </picture>
      <picture className="only-dark">
        <source media="(prefers-reduced-motion: reduce)" srcSet="/wordmark.svg" />
        <img className={className} src="/wordmark-trace-clair.svg" alt="Ragoria" width={340} height={100} />
      </picture>
    </>
  );
}

/** Le nom « Ragoria » de la barre latérale et de l'en-tête : encre sur clair, craie sur sombre. */
export function BrandWordmark({ alt }: { alt: string }) {
  return (
    <>
      <img className="brand-wordmark only-light" src="/wordmark-encre.svg" alt={alt} width={132} height={39} />
      <img className="brand-wordmark only-dark" src="/wordmark.svg" alt={alt} width={132} height={39} />
    </>
  );
}
