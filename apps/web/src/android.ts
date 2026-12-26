// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Application Ragoria pour Android (ADR-0050, ADR-0051) : l'interface tourne dans l'affichage web de
// l'application, qui se signale dans l'agent utilisateur et offre quelques gestes au téléphone.
type Pont = {
  barColor(couleur: string): void;
  share(titre: string, texte: string): boolean;
  server(): string;
  // ADR-0051 (absents des versions 0.1.0 du tout début : toujours tester avant d'appeler)
  voiceStart?(): string;
  voiceFinish?(): void;
  voiceCancel?(): void;
  speak?(texte: string): boolean;
  speakStop?(): void;
  scan?(): boolean;
  pendingScan?(): string;
  // ADR-0052 (0.3.0 et suivantes)
  appInfo?(): string;
  about?(): void;
  // ADR-0096 : reprend dans l'application un accord donné dans le navigateur du téléphone
  canLink?(): boolean;
};

export function isAndroidApp(): boolean {
  return typeof navigator !== "undefined" && /\bRagoriaAndroid\//.test(navigator.userAgent);
}

export function androidBridge(): Pont | null {
  if (!isAndroidApp()) return null;
  return (window as unknown as { RagoriaAndroid?: Pont }).RagoriaAndroid ?? null;
}

/** Adresse « ragoria://serveur » : l'application rouvre son écran « Changer de serveur ». */
export const CHANGE_SERVER_URL = "ragoria://serveur";

/** Événements envoyés par l'application (voix, lecture, scanner). */
export type AndroidEvent =
  | { type: "voice"; event: "preparing" | "listening" | "cancel" | "nothing" }
  | { type: "voice"; event: "level"; level: number }
  | { type: "voice"; event: "partial" | "result"; text: string }
  | { type: "voice"; event: "error"; message: string }
  | { type: "speech"; event: "done" }
  | { type: "scan"; event: "done" | "cancel" };

/** Écoute les événements de l'application ; renvoie de quoi se désabonner. */
export function onAndroidEvent(cb: (e: AndroidEvent) => void): () => void {
  const h = (e: Event) => cb((e as CustomEvent<AndroidEvent>).detail);
  window.addEventListener("ragoria-android", h);
  return () => window.removeEventListener("ragoria-android", h);
}

/** Reconnaissance vocale et lecture sur le téléphone (ADR-0051) ? */
export function nativeVoice(): boolean {
  const b = androidBridge();
  return !!b && typeof b.voiceStart === "function" && typeof b.speak === "function";
}

/** Scanner intelligent sur le téléphone (ADR-0051) ? */
export function nativeScanner(): boolean {
  const b = androidBridge();
  return !!b && typeof b.scan === "function" && typeof b.pendingScan === "function";
}

export type ScanResult = { id: string; name: string; size: number; pages: number; text: boolean };

/** PDF scanné en attente (repris une seule fois), téléchargé depuis l'application. */
export async function takePendingScan(): Promise<{ file: File; info: ScanResult } | null> {
  const brut = androidBridge()?.pendingScan?.() ?? "";
  if (!brut) return null;
  const info = JSON.parse(brut) as ScanResult;
  const r = await fetch(info.id, { cache: "no-store" });
  if (!r.ok) return null;
  const blob = await r.blob();
  return { file: new File([blob], info.name, { type: "application/pdf" }), info };
}

export type AppInfo = { version: string; code: number; update?: { version: string; size: number } };

/** Version de l'application et mise à jour disponible (ADR-0052), ou null avant la 0.3.0. */
export function androidAppInfo(): AppInfo | null {
  const b = androidBridge();
  if (!b || typeof b.appInfo !== "function") return null;
  try {
    return JSON.parse(b.appInfo()) as AppInfo;
  } catch {
    return null;
  }
}
