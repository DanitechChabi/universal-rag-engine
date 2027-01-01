// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
/**
 * Le surligneur de preuve (ADR-0097) : dans l'extrait d'une source, retrouver la phrase qui appuie ce que la
 * réponse affirme juste avant le renvoi [n]. Calculé ici, sans IA : nombres et mots communs, rien d'autre.
 * Sans correspondance nette, rien n'est surligné : une fausse preuve serait pire que pas de surlignage.
 */
export type Piece = { text: string; hit: boolean };

const EMPTY = new Set(
  ("les des une est son ses aux par pour que qui dans sur avec sans pas plus cette ces ceux leur leurs nous vous elle ils elles " +
    "ont ete etre sont fait selon apres documents document extrait article ainsi comme mais donc tout tous toute toutes entre " +
    "the and for are was with from that this which has have not its").split(" "),
);
const NUMBER = /\d{1,3}(?:[ \u00a0\u202f]\d{3})+(?:,\d+)?|\d+(?:[.,/-]\d+)*/g;

/** Un nombre par sa valeur, quelle que soit son écriture : « 22.000 » et « 22 000 », « 4,50 » et « 4.5 ». */
function value(written: string): string {
  let n = written.replace(/[ \u00a0\u202f]/g, "");
  if (/^\d{1,3}(?:\.\d{3})+(?:,\d{1,2})?$/.test(n)) n = n.replace(/\./g, "");
  if (/^\d+[.,]\d+$/.test(n)) n = n.replace(",", ".").replace(/\.?0+$/, "");
  return n.replace(/^0+(?=\d)/, "");
}

// Nombres en lettres (ADR-0110) : « trente jours » d'une loi appuie « 30 jours » de la réponse.
const LETTERS: Record<string, number> = {
  une: 1, vingt: 20, vingts: 20, trente: 30, quarante: 40, cinquante: 50, soixante: 60, septante: 70, huitante: 80, octante: 80, nonante: 90,
};
"un deux trois quatre cinq six sept huit neuf dix onze douze treize quatorze quinze seize".split(" ").forEach((w, i) => (LETTERS[w] = i + 1));
const SPELLED = (() => {
  const sep = "(?: ?[-‐‑–] ?| )";
  const unit = "(?:une?|deux|trois|quatre|cinq|six|sept|huit|neuf)";
  const teen = `(?:dix(?:${sep}(?:sept|huit|neuf))?|onze|douze|treize|quatorze|quinze|seize)`;
  const tens = "(?:vingt|trente|quarante|cinquante|septante|huitante|octante|nonante)";
  const hundred =
    `(?:quatre${sep}vingts?(?:${sep}(?:${teen}|${unit}))?|soixante(?:(?:${sep}et)?${sep}(?:${teen}|${unit}))?` +
    `|${tens}(?:(?:${sep}et)?${sep}${unit})?|${teen}|${unit})`;
  const thousand = `(?:(?:${unit}${sep}cents?|cent)(?:${sep}${hundred})?|${hundred})`;
  const million = `(?:(?:${thousand}${sep})?mille(?:${sep}${thousand})?|${thousand})`;
  const whole =
    `(?:${thousand}${sep}milliards?(?:${sep}${thousand}${sep}millions?)?(?:${sep}${million})?` +
    `|${thousand}${sep}millions?(?:${sep}${million})?|${million})`;
  return new RegExp(`(?<![\\w-])(?<!pour )${whole}(?!\\w)`, "g"); // « dix pour cent » : dix, pas cent
})();

/** Valeur d'un nombre écrit en lettres : « deux cent mille » = 200000. */
export function spelled(words: string): number {
  let total = 0;
  let current = 0;
  for (const w of words.match(/[a-z]+/g) ?? []) {
    if (w.startsWith("vingt") && current % 100 === 4) current += 76; // quatre-vingt
    else if (LETTERS[w]) current += LETTERS[w];
    else if (w.startsWith("cent")) current = Math.max(current, 1) * 100;
    else if (w !== "et") {
      total += Math.max(current, 1) * (w === "mille" ? 1e3 : w.startsWith("milliard") ? 1e9 : 1e6);
      current = 0;
    }
  }
  return total + current;
}

const fold = (t: string) => t.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/œ/g, "oe");

/** Mots porteurs de sens (racine courte : « mensuel » et « mensuelle » se valent) et nombres (« 450 000 » = 450000). */
export function terms(text: string): Map<string, number> {
  const out = new Map<string, number>();
  const digits = fold(text).replace(NUMBER, (n) => {
    out.set(`#${value(n)}`, 3);
    return " ";
  });
  // Les petits nombres (« deux parties ») sont partout : ils comptent comme un mot.
  const rest = digits.replace(/\s+/g, " ").replace(SPELLED, (words) => {
    const n = spelled(words);
    const key = `#${n}`;
    if (n > 1) out.set(key, Math.max(out.get(key) ?? 0, n < 10 ? 1 : 3));
    return " ";
  });
  for (const w of rest.match(/[a-z]{3,}/g) ?? []) if (!EMPTY.has(w)) out.set(w.replace(/(?:es|s|x|e)$/, "").slice(0, 6), 1);
  return out;
}

/** Ce que la réponse affirme avec le renvoi [rank] : la phrase qui le porte, sans mise en forme. */
export function claims(answer: string, rank: number): string[] {
  const out: string[] = [];
  const ref = new RegExp(`\\[(?:\\d+\\s*[,;]\\s*)*${rank}(?:\\s*[,;]\\s*\\d+)*\\]`);
  for (const line of answer.split("\n")) {
    if (!ref.test(line)) continue;
    // Un renvoi placé après le point appartient à la phrase qui précède.
    const sentences = line.replace(/([.!?…])((?:\s*\[[\d,;\s]+\])+)/g, "$2$1").split(/(?<=[.!?…])\s+(?=\S)/);
    for (const s of sentences) if (ref.test(s)) out.push(s.replace(/\[[\d,;\s]+\]/g, " ").replace(/[*_`#>|]/g, " ").trim());
  }
  return out.filter(Boolean);
}

/** Phrases de l'extrait, avec leur position. Un retour à la ligne en plein milieu d'une phrase (PDF) ne coupe pas. */
function sentencesOf(text: string): [number, number][] {
  const out: [number, number][] = [];
  const cut = /[.!?;…](?=\s)|\n/g;
  let from = 0;
  const push = (to: number) => {
    const raw = text.slice(from, to);
    const start = from + (raw.length - raw.trimStart().length);
    const end = from + raw.trimEnd().length;
    if (end > start) out.push([start, end]);
    from = to;
  };
  for (const m of text.matchAll(cut)) {
    const to = m.index + 1;
    // « Art. 5 », « M. Dossou » : un mot de trois lettres au plus n'achève pas une phrase.
    if (m[0] === "\n") {
      // Fin de paragraphe, nouvelle puce ou ligne courte (titre, champ) suivie d'une majuscule ; sinon, la mise en page.
      const line = text.slice(text.lastIndexOf("\n", to - 2) + 1, to - 1);
      const next = text.slice(to);
      if (!/^\s*(?:\n|[-•–*]\s|\d+[.)]\s)/.test(next) && !(line.length < 50 && /^\s*[A-ZÀ-Ý]/.test(next)) && !/[.:;!?]\s*$/.test(line)) continue;
    }
    if (m[0] === "." && /(?:^|[\s(])[A-Za-zÀ-ÿ]{1,3}\.$/.test(text.slice(Math.max(0, to - 6), to))) continue;
    push(to);
  }
  push(text.length);
  return out;
}

/** Phrases ou lignes qui appuient ces affirmations (au plus quatre), par leur rang. */
function supporting(found: Map<string, number>[], said: string[]): number[] {
  const chosen = new Set<number>();
  for (const claim of said) {
    const wanted = terms(claim);
    const total = [...wanted.values()].reduce((x, y) => x + y, 0);
    const left = new Map(wanted);
    for (let round = 0; round < 2 && chosen.size < 4; round++) {
      let best = -1;
      let score = 0;
      let hits = 0;
      found.forEach((words, i) => {
        let s = 0;
        let n = 0;
        for (const [w, weight] of left) if (words.has(w)) (s += weight), n++;
        if (s > score) [best, score, hits] = [i, s, n];
      });
      // Première phrase : au moins deux éléments communs et le tiers de l'affirmation. La seconde doit ajouter autant.
      if (best < 0 || hits < 2 || score < Math.max(3, total / 3)) break;
      chosen.add(best);
      for (const w of found[best].keys()) left.delete(w);
    }
  }
  return [...chosen].sort((x, y) => x - y);
}

/** Positions de l'extrait à surligner pour ces affirmations. */
export function proofs(excerpt: string, said: string[]): [number, number][] {
  const sentences = sentencesOf(excerpt);
  return supporting(sentences.map(([a, b]) => terms(excerpt.slice(a, b))), said).map((i) => sentences[i]);
}

/** Passage tiré d'un tableau (Word, Excel ou PDF) : ses cases, et celles qui prouvent la réponse (ADR-0116). */
export type TableProof = { caption: string; head: string[]; rows: { cells: string[]; hit: boolean; marks: boolean[] }[] };

const cells = (line: string) => line.split("|").map((c) => c.trim());

/** Null si l'extrait n'est pas un tableau : une légende facultative, puis des lignes « a | b | c ». */
export function tableProof(excerpt: string, answer: string, rank: number, more: string[] = []): TableProof | null {
  const lines = excerpt.split("\n").filter((l) => l.trim());
  const first = lines.findIndex((l) => l.includes("|"));
  if (first < 0 || first > 1 || lines.length - first < 2 || lines.slice(first).some((l) => !l.includes("|"))) return null;
  const [head, ...body] = lines.slice(first).map(cells);
  const said = [...claims(answer, rank), ...more];
  const wanted = new Set(said.flatMap((c) => [...terms(c).keys()]));
  const chosen = new Set(supporting(body.map((r) => terms(r.join(" \n "))), said));
  const rows = body.map((r, i) => {
    const hit = chosen.has(i);
    // Dans la ligne retenue, les cases dont un nombre est repris par la réponse ; à défaut, la ligne suffit.
    return { cells: r, hit, marks: r.map((c) => hit && [...terms(c)].some(([w, weight]) => weight === 3 && wanted.has(w))) };
  });
  return { caption: lines.slice(0, first).join(" "), head, rows };
}

/** L'extrait découpé : `hit` marque la preuve. `more` : ce que le calcul affirme de cette source (ADR-0103). */
export function highlightProof(excerpt: string, answer: string, rank: number, more: string[] = []): Piece[] {
  const out: Piece[] = [];
  let at = 0;
  for (const [a, b] of proofs(excerpt, [...claims(answer, rank), ...more])) {
    if (a > at) out.push({ text: excerpt.slice(at, a), hit: false });
    out.push({ text: excerpt.slice(a, b), hit: true });
    at = b;
  }
  if (at < excerpt.length) out.push({ text: excerpt.slice(at), hit: false });
  return out;
}

/** Les pages d'un document citées par une réponse, sans doublon et dans l'ordre : « page 2 » et « pages 4-5 » donnent
 * « 2, 4-5 ». Vide s'il n'en a pas. */
export function citedPages(citations: { document_id: string; pages: string | null }[], documentId: string): string {
  const pages = [...new Set(citations.filter((c) => c.document_id === documentId).map((c) => (c.pages ?? "").replace(/^\D+/, "")))]
    .filter(Boolean)
    .sort((x, y) => parseInt(x, 10) - parseInt(y, 10));
  return pages.slice(0, 3).join(", ") + (pages.length > 3 ? "…" : "");
}
