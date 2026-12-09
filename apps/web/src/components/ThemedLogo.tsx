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
      <img className={`${className ?? ""} only-light`} src="/wordmark-trace-encre.svg" alt="Ragoria" width={340} height={100} />
      <img className={`${className ?? ""} only-dark`} src="/wordmark-trace-clair.svg" alt="Ragoria" width={340} height={100} />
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
