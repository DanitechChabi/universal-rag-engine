// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Typographie française : espace insécable devant « ? ! : ; », après « et avant ». Sans elle, un signe
// se retrouve seul en début de ligne sur un écran étroit. Appliquée une fois à tous les textes de
// l'interface (i18n.ts), y compris ceux construits à partir d'une valeur.
const NB = "\u00a0";

export function french(text: string): string {
  return text.replace(/ (?=[?!:;»])/g, NB).replace(/« (?=\S)/g, `«${NB}`);
}

/** Retire les insécables d'un texte envoyé au serveur : une question suggérée se cherche comme une question tapée. */
export const plainSpaces = (text: string) => text.replace(/[\u00a0\u202f]/g, " ");

export function typeset<T>(value: T): T {
  if (typeof value === "string") return french(value) as T;
  if (typeof value === "function") {
    const f = value as unknown as (...args: unknown[]) => unknown;
    return ((...args: unknown[]) => typeset(f(...args))) as T;
  }
  if (Array.isArray(value)) return value.map((v) => typeset(v)) as T;
  // Objets simples seulement : une date ou un élément React traverse sans être touché.
  if (value !== null && typeof value === "object" && Object.getPrototypeOf(value) === Object.prototype && !("$$typeof" in value)) {
    return Object.fromEntries(Object.entries(value).map(([k, v]) => [k, typeset(v)])) as T;
  }
  return value;
}
