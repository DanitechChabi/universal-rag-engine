// Application Ragoria pour Android (ADR-0050) : l'interface tourne dans l'affichage web de
// l'application, qui se signale dans l'agent utilisateur et offre trois gestes au téléphone.
type Pont = { barColor(couleur: string): void; share(titre: string, texte: string): boolean; server(): string };

export function isAndroidApp(): boolean {
  return typeof navigator !== "undefined" && /\bRagoriaAndroid\//.test(navigator.userAgent);
}

export function androidBridge(): Pont | null {
  if (!isAndroidApp()) return null;
  return (window as unknown as { RagoriaAndroid?: Pont }).RagoriaAndroid ?? null;
}

/** Adresse « ragoria://serveur » : l'application rouvre son écran « Changer de serveur ». */
export const CHANGE_SERVER_URL = "ragoria://serveur";
