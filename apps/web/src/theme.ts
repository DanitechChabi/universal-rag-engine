// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
import { androidBridge } from "./android";
// Préférence d'affichage (sans donnée sensible) : système, clair ou sombre.
export type Theme = "system" | "light" | "dark";
const KEY = "urag.theme";

export function readTheme(): Theme {
  try {
    const v = localStorage.getItem(KEY);
    return v === "light" || v === "dark" ? v : "system";
  } catch {
    return "system";
  }
}

export function applyTheme(theme: Theme): void {
  const root = document.documentElement;
  if (theme === "system") root.removeAttribute("data-theme");
  else root.setAttribute("data-theme", theme);
  syncStatusBar();
  window.dispatchEvent(new CustomEvent("urag-theme", { detail: theme })); // bouton du menu et Paramètres restent d'accord
  try {
    localStorage.setItem(KEY, theme);
  } catch {
    // stockage indisponible : la préférence ne sera pas retenue
  }
}

export const nextTheme = (t: Theme): Theme => (t === "system" ? "light" : t === "light" ? "dark" : "system");

let override: string | null = null;

/** Couleur de la barre d'état du téléphone (application installée) : celle de l'en-tête, selon le thème. */
export function syncStatusBar(): void {
  const forced = document.documentElement.getAttribute("data-theme");
  const dark = forced ? forced === "dark" : window.matchMedia?.("(prefers-color-scheme: dark)").matches;
  const color = override ?? (dark ? "#09090a" : "#fafafa");
  document.querySelector('meta[name="theme-color"]')?.setAttribute("content", color);
  androidBridge()?.barColor(color);
}

/** Un écran au fond propre (la connexion, sombre en haut) impose sa couleur ; null rend la main au thème. */
export function overrideStatusBar(color: string | null): void {
  override = color;
  syncStatusBar();
}
