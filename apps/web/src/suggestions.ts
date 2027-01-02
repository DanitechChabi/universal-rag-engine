// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
import type { Citation } from "./chat";

/**
 * « Pour aller plus loin » : analyses proposées sous la dernière réponse, portant sur les documents
 * qu'elle vient de citer. Rien n'est inventé ni demandé au modèle : chaque suggestion relance une
 * analyse existante (§8.5) restreinte à ces documents par le filtre `document_ids` (ADR-0041), qui
 * s'ajoute aux droits de l'utilisateur sans jamais les remplacer.
 */
export type SuggestedDoc = { id: string; name: string };
/** Une question à laquelle un document répond, et la page de la réponse (ADR-0148). */
export type DocQuestion = { text: string; place: string | null };
export type Suggestion = { task: string | null; label: string; question: string; docs: SuggestedDoc[]; place?: string | null };

const MAX_DOCS = 5; // limite du filtre document_ids côté API
const SHORT = 40;

function short(title: string): string {
  return title.length > SHORT ? `${title.slice(0, SHORT - 1).trimEnd()}…` : title;
}

function list(names: string[]): string {
  const q = names.map((n) => `« ${n} »`);
  return q.length === 1 ? q[0]! : `${q.slice(0, -1).join(", ")} et ${q[q.length - 1]}`;
}

/** Documents cités, accessibles et titrés, dans l'ordre de leur première citation. */
export function citedDocuments(citations: Citation[]): SuggestedDoc[] {
  const seen = new Map<string, SuggestedDoc>();
  for (const c of [...citations].sort((x, y) => x.rank - y.rank)) {
    // Pages web (ADR-0056) : pas de document à analyser.
    if (c.web || !c.title || c.accessible === false || seen.has(c.document_id)) continue;
    seen.set(c.document_id, { id: c.document_id, name: c.title });
  }
  return [...seen.values()].slice(0, MAX_DOCS);
}

const EMPTY = new Set(
  "quel quelle quels quelles est sont etait les des une aux cet cette ces que qui quoi combien quand comment dans pour par sur elle faut cela".split(" "),
);
const words = (q: string) =>
  (q.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().match(/[a-z0-9]{3,}/g) ?? []).filter((w) => !EMPTY.has(w));

/** Les questions du document qui n'ont pas encore été posées ici, même avec d'autres mots autour. */
export function unasked(own: DocQuestion[], asked: string[]): DocQuestion[] {
  const said = asked.map((q) => new Set(words(q)));
  return own.filter((q) => !said.some((s) => words(q.text).every((w) => s.has(w))));
}

/** Après ces analyses, le document a encore à dire ; après un papier expliqué ou un code, la suite est ailleurs. */
export const keepsAsking = (task?: string | null) => !task || ["synthese", "extraction", "chronologie", "versions"].includes(task);

/** Un site ou un code vient d'être écrit (ADR-0100) : la suite, c'est de le faire évoluer ou de le comprendre. */
const CODED: Record<string, [label: string, question: string][]> = {
  site: [
    ["Changer la palette", "Change la palette de couleurs du site, avec une autre teinte d'accent"],
    ["Ajouter un tableau récapitulatif", "Ajoute au site un tableau récapitulatif tiré des documents"],
    ["Expliquer le code", "Explique ce code simplement, fichier par fichier"],
  ],
  code: [
    ["Expliquer ce code", "Explique ce code simplement, étape par étape"],
    ["Ajouter des essais", "Ajoute à ce code des essais, avec un cas limite"],
    ["Mieux vérifier les saisies", "Améliore ce code : vérifie chaque saisie et explique l'erreur"],
  ],
};

/** Site écrit d'après une description (ADR-0111) : les photos, le style et les textes se retouchent sur l'aperçu. */
const DESCRIBED: [label: string, question: string][] = [
  ["Raccourcir les textes", "Raccourcis les textes du site"],
  ["Ajouter des questions fréquentes", "Ajoute une section de questions fréquentes, d'après ma description"],
  ["Passer le site en anglais", "Traduis le site en anglais"],
];

export function suggestions(citations: Citation[], task?: string | null, max = 3, described = false): Suggestion[] {
  const coded = described ? DESCRIBED : task ? CODED[task] : undefined;
  if (coded) return coded.map(([label, question]) => ({ task: null, label, question, docs: [] }));
  const docs = citedDocuments(citations);
  if (docs.length === 0) return [];
  const names = docs.map((d) => d.name);
  const one = docs.length === 1;
  const target = one ? `« ${short(names[0]!)} »` : `ces ${docs.length} documents`;
  // Un papier vient d'être expliqué (ADR-0090) : la suite, c'est y répondre, pas l'analyser encore.
  if (task === "papier")
    return [
      {
        task: "redaction",
        label: "Préparer ma réponse",
        question: `Rédige ma réponse à ${list(names)} : une lettre courte et polie, avec les références du papier`,
        docs,
      },
      { task: null, label: "Et si je ne fais rien ?", question: "Que se passe-t-il si je ne fais rien ?", docs },
      { task: null, label: "Puis-je contester ?", question: "Est-ce que je peux contester, comment et avant quand ?", docs },
    ];
  const all: Suggestion[] = [];
  // Un seul document, qui a déjà changé (ADR-0061) : voir ce qui a changé depuis la version précédente.
  if (one && citations.some((c) => c.document_id === docs[0]!.id && (c.versions ?? 1) > 1))
    all.push({
      task: "versions",
      label: `Ce qui a changé dans ${target}`,
      question: `Qu'est-ce qui a changé dans « ${names[0]} » depuis la version précédente ?`,
      docs,
    });
  if (!one)
    all.push(
      { task: "comparaison", label: `Comparer ${target}`, question: `Compare ${list(names)}`, docs },
      {
        task: "contradictions",
        label: `Contradictions entre ${target}`,
        question: `Y a-t-il des contradictions entre ${list(names)} ?`,
        docs,
      },
    );
  all.push(
    { task: "synthese", label: `Synthèse de ${target}`, question: `Fais la synthèse de ${list(names)}`, docs },
    {
      task: "extraction",
      label: `Dates, montants et parties de ${target}`,
      question: `Extrais les dates, montants et parties de ${list(names)}`,
      docs,
    },
    { task: "chronologie", label: `Chronologie de ${target}`, question: `Retrace la chronologie de ${list(names)}`, docs },
  );
  return all.filter((s) => s.task !== task).slice(0, max);
}
