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
  try {
    localStorage.setItem(KEY, theme);
  } catch {
    // stockage indisponible : la préférence ne sera pas retenue
  }
}

export const nextTheme = (t: Theme): Theme => (t === "system" ? "light" : t === "light" ? "dark" : "system");

/** Couleur de la barre d'état du téléphone (application installée) : celle de l'en-tête, selon le thème. */
export function syncStatusBar(): void {
  const meta = document.querySelector('meta[name="theme-color"]');
  if (!meta) return;
  const forced = document.documentElement.getAttribute("data-theme");
  const dark = forced ? forced === "dark" : window.matchMedia?.("(prefers-color-scheme: dark)").matches;
  meta.setAttribute("content", dark ? "#0a0a0a" : "#f3f2ee");
}
