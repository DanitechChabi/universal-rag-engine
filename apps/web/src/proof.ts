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

const CITED = /\[\d[\d,;\s]*\]/;

/** Les phrases qui portent le renvoi [rank], sans mise en forme, et celles d'avant, dans le paragraphe, qui n'en portent aucun. */
function said(answer: string, rank: number): { own: string[]; before: string[] } {
  const own: string[] = [];
  const before: string[] = [];
  const ref = new RegExp(`\\[(?:\\d+\\s*[,;]\\s*)*${rank}(?:\\s*[,;]\\s*\\d+)*\\]`);
  for (const line of answer.split("\n")) {
    if (!ref.test(line)) continue;
    // Un renvoi placé après le point appartient à la phrase qui précède.
    const sentences = line.replace(/([.!?…])((?:\s*\[[\d,;\s]+\])+)/g, "$2$1").split(/(?<=[.!?…])\s+(?=\S)/);
    let waiting: string[] = []; // phrases sans renvoi, la plus proche en tête
    for (const s of sentences) {
      const plain = s.replace(/\[[\d,;\s]+\]/g, " ").replace(/[*_`#>|]/g, " ").trim();
      if (ref.test(s)) {
        own.push(plain);
        before.push(...waiting);
      }
      waiting = CITED.test(s) ? [] : [plain, ...waiting];
    }
  }
  return { own: own.filter(Boolean), before: before.filter(Boolean) };
}

/** Ce que la réponse affirme avec le renvoi [rank] : la phrase qui le porte. */
export const claims = (answer: string, rank: number): string[] => said(answer, rank).own;

/** Les phrases qui attendent ce renvoi (ADR-0147) : une IA en met souvent un seul au bout de deux ou trois phrases. */
export const earlier = (answer: string, rank: number): string[] => said(answer, rank).before;

/** Une puce (ou tout autre signe), un numéro, un titre ouvrent leur propre ligne. */
const OPENS =
  /^\s*(?:[^\p{L}\p{N}\s"'«“(]|\(?\w{1,3}[.)]\s|X\s|(?:titre|livre|partie|chapitre|section|sous-section|paragraphe|article|art\.|annexe)\s)/iu;
/** Un mot, ou une virgule, qui appelle la suite : aucune ligne ne finit là par choix. */
const CALLS =
  /(?:,|(?:^|[\s'’])(?:de|du|des|d['’]|la|le|les|l['’]|à|au|aux|et|ou|en|par|pour|sur|dans|avec|sous|une?|cet?|cette|ces|sa|son|ses|leurs?|que|qui|dont|présente?s?|autres?|même?s?|dite?s?))$/i;
/** Un mot qui commence une phrase : après un nom propre, c'est elle qui débute. */
const STARTS =
  /^\s*(?:l[ae]s?|l['’]|une?|des|du|cet?|cette|ces|ils?|elles?|en|aux?|à|dans|pour|par|sur|si|tou[ts]|toutes?|sont|est|chaque|lorsqu\w*|nul|après|avant|toutefois|the|an?|this|these|in|if|it|all|each|any)(?![\p{L}-])/iu;
/**
 * Un PDF ou un scan coupe ses phrases au bord de la feuille (ADR-0147). La lecture en recolle la plupart ; restent les noms propres en
 * début de ligne (« l'entreprise Sèdjro ⏎ Bâtiment ») et les lignes d'un scan prises pour des paragraphes. Ces retours-là deviennent
 * des espaces, pour que la phrase se lise d'un trait. La longueur ne change pas : les positions à surligner non plus. Un titre, une
 * liste, un tableau gardent leurs lignes ; dans le doute, la ligne reste.
 */
export function reflow(text: string): string {
  if (/^[^\n]*\|/m.test(text)) return text;
  return text.replace(/\n+/g, (breaks, at: number) => {
    const line = text.slice(text.lastIndexOf("\n", at - 1) + 1, at).trim();
    const next = text.slice(at + breaks.length);
    if (/[.:;!?…]["»”]?$/.test(line) || OPENS.test(next)) return breaks;
    const name = line.length >= 45 && /(?:^|[\s'’])\p{Lu}[\p{L}'’-]+$/u.test(line) && !STARTS.test(next); // « Comité de Politique ⏎ Monétaire »
    const split = breaks.length > 1 && line.length >= 25 && /^\s*[a-zß-ÿœ]/.test(next); // un paragraphe ne commence pas par une minuscule
    const goesOn = CALLS.test(line) ? breaks.length === 1 || /^\s*\p{Ll}/u.test(next) : split || (breaks.length === 1 && name);
    return goesOn ? " ".padEnd(breaks.length, "\u200b") : breaks;
  });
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

/** Phrases ou lignes qui appuient ces affirmations (au plus quatre), par leur rang ; `chosen` : déjà retenues. */
function supporting(found: Map<string, number>[], said: string[], chosen = new Set<number>()): number[] {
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

const WHOLE = 25; // signes : en dessous, un intertitre (« Article 2 - Loyer. »), qui ne prouve pas une phrase sans renvoi
const NONE = new Map<string, number>();

/** Positions de l'extrait à surligner : ce qui appuie `own`, puis ce qui appuie `before`, les phrases qui attendaient le renvoi. */
export function proofs(excerpt: string, own: string[], before: string[] = []): [number, number][] {
  const sentences = sentencesOf(excerpt);
  const found = sentences.map(([a, b]) => terms(excerpt.slice(a, b)));
  const first = supporting(found, own);
  const all = supporting(found.map((words, i) => (sentences[i][1] - sentences[i][0] < WHOLE ? NONE : words)), before, new Set(first));
  return all.map((i) => sentences[i]);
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
  const said = [...claims(answer, rank), ...more, ...earlier(answer, rank)];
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
  for (const [a, b] of proofs(excerpt, [...claims(answer, rank), ...more], earlier(answer, rank))) {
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
