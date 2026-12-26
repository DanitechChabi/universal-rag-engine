// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Pages de l'application et mots par lesquels on les cherche : une adresse fausse propose la page la plus proche au
// lieu d'une impasse.
import { AUDIT, CAN_ASK, DOC_ADMIN, ORG_ADMIN } from "./auth";
import { t } from "./i18n";

type Page = { to: string; label: string; words: string[]; roles?: string[] };

export const PAGES: Page[] = [
  { to: "/", label: t.nav.assistant, words: ["assistant", "accueil", "conversation", "question", "chat", "home"], roles: CAN_ASK },
  { to: "/mes-documents", label: t.nav.myDocuments, words: ["document", "documents", "depot", "papier", "fichier", "upload"], roles: CAN_ASK },
  { to: "/taches", label: t.nav.tasks, words: ["tache", "taches", "circuit", "validation", "rappel", "echeance"], roles: CAN_ASK },
  { to: "/agents", label: t.nav.agents, words: ["agent", "agents", "assistants"], roles: CAN_ASK },
  {
    to: "/parametres?section=connecteurs",
    label: t.settings.sections.connecteurs!,
    words: ["compte", "comptes", "service", "courriel", "mail", "gmail", "outlook"],
  },
  { to: "/parametres?section=securite", label: t.settings.sections.securite!, words: ["securite", "passe", "password"] },
  { to: "/parametres", label: t.settings.title, words: ["parametre", "parametres", "reglage", "reglages", "profil", "settings"] },
  { to: "/connecteurs", label: t.nav.sources, words: ["connecteur", "connecteurs", "source", "sources", "dossier"], roles: DOC_ADMIN },
  { to: "/tableau-de-bord", label: t.nav.dashboard, words: ["tableau", "bord", "dashboard", "statistique"], roles: DOC_ADMIN },
  { to: "/renommage", label: t.nav.renaming, words: ["renommage", "renommer", "nommage"], roles: DOC_ADMIN },
  { to: "/journal", label: t.nav.audit, words: ["journal", "audit"], roles: AUDIT },
  { to: "/administration", label: t.nav.admin, words: ["administration", "admin", "utilisateur", "utilisateurs"], roles: ORG_ADMIN },
];

const plain = (s: string) =>
  s
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase();

/** Nombre de lettres à changer pour passer d'un mot à l'autre. */
function distance(a: string, b: string): number {
  let row = Array.from({ length: b.length + 1 }, (_, i) => i);
  for (let i = 1; i <= a.length; i++) {
    const next = [i];
    for (let j = 1; j <= b.length; j++) next[j] = Math.min(row[j]! + 1, next[j - 1]! + 1, row[j - 1]! + (a[i - 1] === b[j - 1] ? 0 : 1));
    row = next;
  }
  return row[b.length]!;
}

/** Page la plus proche de l'adresse tapée, parmi celles que la personne peut ouvrir ; rien plutôt qu'un hasard. */
export function closestPage(path: string, can: (...roles: string[]) => boolean): Page | null {
  let typed = path;
  try {
    typed = decodeURIComponent(path);
  } catch {
    // adresse mal encodée : lue telle quelle
  }
  const said = plain(typed)
    .split(/[^a-z0-9]+/)
    .filter((w) => w.length >= 4);
  let best: { page: Page; score: number } | null = null;
  for (const page of PAGES) {
    if (page.roles && !can(...page.roles)) continue;
    for (const w of said)
      for (const word of page.words) {
        const d = distance(w, word);
        if (d > (word.length >= 6 ? 2 : 1)) continue;
        const score = word.length - 2 * d;
        if (!best || score > best.score) best = { page, score };
      }
  }
  return best?.page ?? null;
}
