// Heure dorée (ADR-0070) : la lumière dorée de l'interface suit la journée de l'utilisateur.
// Le matin elle vient de la gauche, à midi d'en haut, le soir de la droite ; la nuit elle s'adoucit.
// Purement décoratif : deux variables CSS, recalculées tous les quarts d'heure.

export type Daylight = { x: number; a: number; phase: "aube" | "jour" | "soir" | "nuit" };

const RISE = 6;
const SET = 20;

/** Position (en % de la largeur) et intensité (0 à 1) de la lumière à une heure donnée. */
export function daylight(date: Date): Daylight {
  const h = date.getHours() + date.getMinutes() / 60;
  if (h < RISE || h >= SET) return { x: 50, a: 0.55, phase: "nuit" };
  const t = (h - RISE) / (SET - RISE); // 0 au lever, 1 au coucher
  const x = Math.round(12 + t * 76);
  const a = Math.round((0.7 + 0.3 * Math.sin(Math.PI * t)) * 100) / 100;
  const phase = h < 9 ? "aube" : h < 17 ? "jour" : "soir";
  return { x, a, phase };
}

export function applyDaylight(date = new Date(), root = document.documentElement): void {
  const d = daylight(date);
  root.style.setProperty("--sun-x", `${d.x}%`);
  root.style.setProperty("--sun-a", String(d.a));
  root.dataset.daylight = d.phase;
}

export function startDaylight(): () => void {
  applyDaylight();
  const id = window.setInterval(() => applyDaylight(), 15 * 60_000);
  return () => window.clearInterval(id);
}
