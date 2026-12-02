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
