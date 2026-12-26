// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// « Comprendre un papier » (ADR-0090) : relevé d'un papier et échéances, établis par le serveur sans IA. Ici, la
// façon de les dire, sans rendu.
import { api } from "./api";

export type DeadlineKind = "paiement" | "reponse" | "rendez_vous" | "expiration" | "resiliation" | "autre";
export type Deadline = {
  genre: DeadlineKind;
  date: string | null;
  jours_restants: number | null;
  delai_jours: number | null;
  estimee: boolean; // date calculée à partir d'un délai (« sous 30 jours »)
  phrase: string;
  rappel: { id: string; regle: boolean } | null;
};
/** ``douteux`` : le papier a les signes nets d'une arnaque ; ses dates ne sont jamais rappelées sans le dire. */
export type OwnedDeadline = Deadline & { document_id: string; title: string; douteux?: boolean };
export type AlertLevel = "rien" | "verifier" | "attention";
export type Paper = {
  document_id: string;
  title: string;
  date_du_papier: string | null;
  lisible: boolean;
  echeances: Deadline[];
  sommes: { texte: string; phrase: string }[];
  vigilance: { niveau: AlertLevel; signes: { code: string; phrase: string; net: boolean }[] };
};

export const paperQuery = (id: string) => ({
  queryKey: ["paper", id],
  queryFn: () => api<Paper>(`/documents/${id}/papier`),
  retry: false,
});
export const deadlinesQuery = {
  queryKey: ["deadlines"],
  queryFn: () => api<{ items: OwnedDeadline[]; papiers: number }>("/me/echeances"),
  staleTime: 60_000,
};

export type Tone = "passe" | "urgent" | "proche" | "loin" | "regle";

/** Compte à rebours dit comme on le dirait à voix haute. */
export function countdown(d: Pick<Deadline, "jours_restants" | "delai_jours" | "rappel">): { text: string; tone: Tone } {
  if (d.rappel?.regle) return { text: "Réglé", tone: "regle" };
  const n = d.jours_restants;
  if (n === null) return { text: d.delai_jours === 1 ? "Délai : 1 jour" : `Délai : ${d.delai_jours} jours`, tone: "loin" };
  if (n < 0) return { text: n === -1 ? "C'était hier" : `Dépassé de ${-n} jours`, tone: "passe" };
  if (n === 0) return { text: "C'est aujourd'hui", tone: "urgent" };
  if (n === 1) return { text: "C'est demain", tone: "urgent" };
  if (n <= 60) return { text: `Dans ${n} jours`, tone: n <= 3 ? "urgent" : n <= 14 ? "proche" : "loin" };
  const months = Math.round(n / 30.4);
  if (months < 24) return { text: `Dans ${months} mois environ`, tone: "loin" };
  return { text: `Dans ${Math.round(n / 365)} ans environ`, tone: "loin" };
}

/** « 15 janvier 2027 » en deux temps : le jour en grand, le mois dessous (l'année seulement si elle change). */
export function calendarLeaf(date: string, now = new Date()): { day: string; month: string; full: string } {
  const [y, m, d] = date.split("-").map(Number);
  const at = new Date(y!, m! - 1, d!);
  const month = at.toLocaleDateString("fr-FR", { month: "short" }).replace(".", "");
  return {
    day: String(d),
    month: y === now.getFullYear() ? month : `${month} ${y}`,
    full: at.toLocaleDateString("fr-FR", { weekday: "long", day: "numeric", month: "long", year: "numeric" }),
  };
}

/** Échéances encore utiles à montrer : ni réglées, ni dépassées depuis longtemps ; les plus proches d'abord. */
export function upcoming<T extends Deadline>(items: T[], limit = 3): T[] {
  return items.filter((d) => !d.rappel?.regle && d.jours_restants !== null && d.jours_restants >= -7).slice(0, limit);
}

export const agendaHref = (base: string, documentId: string, date: string) =>
  `${base}/documents/${documentId}/papier/agenda.ics?jour=${date}`;
