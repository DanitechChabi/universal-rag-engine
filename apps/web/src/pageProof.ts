// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
/**
 * La preuve sur la vraie page (ADR-0133). Le serveur donne l'image de la page et la place de chaque mot ; ici, on y
 * retrouve la phrase déjà surlignée dans l'extrait. Sans correspondance nette, la page se montre sans surlignage : une
 * fausse preuve serait pire que pas de surlignage.
 */
import { highlightProof, tableProof } from "./proof";

/** Un mot et sa place, en dix-millièmes de la page : gauche, haut, droite, bas. */
export type PageWord = [text: string, x0: number, y0: number, x1: number, y1: number];
export type PageView = { page: number; pages: number; width: number; height: number; image: string; words: PageWord[] };
/** Un trait de surligneur, en pourcentage de la page. */
export type Place = { left: number; top: number; width: number; height: number };

const RUN = 12; // signes : en dessous, un morceau commun ne prouve rien
const SHARE = 0.6; // part de la phrase à retrouver dans la page
const WIDE = 1500; // écart entre deux mots d'une même ligne qui appartiennent à deux colonnes

/** Lettres et chiffres seulement : ni accents, ni espaces, ni traits d'union. « loca-⏎taire » vaut « locataire ». */
const plain = (t: string) => t.toLowerCase().normalize("NFKD").replace(/œ/g, "oe").replace(/[^\p{L}\p{N}]+/gu, "");

/** Le serveur sait-il dessiner les pages de ce document ? Les mêmes formats que urag_core.page_image. */
export const drawable = (extension: string | null | undefined) => /^\.?(?:pdf|png|jpe?g|tiff?)$/i.test(extension ?? "");

/** Première et dernière page d'une citation : « page 2 » → [2, 2], « pages 4-6 » → [4, 6]. */
export function pageRange(pages: string | null | undefined): [number, number] | null {
  const m = /^pages? (\d+)(?:-(\d+))?$/.exec(pages ?? "");
  return m && Number(m[1]) > 0 ? [Number(m[1]), Number(m[2] ?? m[1])] : null;
}

/** Les pages où chercher la phrase, dans l'ordre : celles de la citation, puis celle d'avant quand l'extrait en reprend
 * la fin (« … »). Mesuré sur 888 phrases de 20 textes officiels : 89 % retrouvées sans cette page, 99,9 % avec elle. */
export function pagesToTry(pages: string | null | undefined, excerpt: string): number[] {
  const range = pageRange(pages);
  if (!range) return [];
  const [first, last] = range;
  const out = Array.from({ length: Math.min(last - first, 2) + 1 }, (_, i) => first + i);
  return excerpt.startsWith("…") && first > 1 ? [...out, first - 1] : out;
}

/** Ce qui est surligné dans l'extrait : des phrases, ou les cases d'une ligne de tableau. */
export function proofPassages(excerpt: string, answer: string, rank: number, more: string[] = []): string[][] {
  const table = tableProof(excerpt, answer, rank, more);
  if (table) return table.rows.filter((r) => r.hit).map((r) => r.cells.filter(Boolean));
  return highlightProof(excerpt, answer, rank, more).filter((p) => p.hit).map((p) => [p.text]);
}

/** L'endroit le plus proche de `from` où se trouve ce morceau ; -1 s'il n'y est pas. */
function near(text: string, piece: string, from: number): number {
  const next = text.indexOf(piece, Math.max(0, from));
  const before = text.lastIndexOf(piece, Math.max(0, from));
  return next < 0 || (before >= 0 && from - before < next - from) ? before : next;
}

/** Où chercher d'abord : la même phrase revient parfois deux fois dans une page. */
function expected(text: string, excerpt: string, needle: string): number {
  for (let k = 0; k + 30 <= excerpt.length; k += 10) {
    const at = text.indexOf(excerpt.slice(k, k + 30));
    if (at >= 0) return at - k + Math.max(0, excerpt.indexOf(needle));
  }
  return 0;
}

/** Les morceaux de la page qui portent cette phrase, ou null. Un en-tête, une note ou une colonne peut la couper. */
function located(text: string, needle: string, from: number): [number, number][] | null {
  const whole = near(text, needle, from);
  if (whole >= 0) return [[whole, whole + needle.length]];
  const found: [number, number][] = [];
  let covered = 0;
  for (let i = 0; i + RUN <= needle.length; ) {
    if (!text.includes(needle.slice(i, i + RUN))) {
      i++;
      continue;
    }
    let sure = RUN;
    let most = needle.length - i;
    while (sure < most) {
      const half = (sure + most + 1) >> 1;
      if (text.includes(needle.slice(i, i + half))) sure = half;
      else most = half - 1;
    }
    const at = near(text, needle.slice(i, i + sure), from);
    found.push([at, at + sure]);
    covered += sure;
    from = at + sure;
    i += sure;
  }
  return covered >= needle.length * SHARE ? found : null;
}

/** La ligne de la page qui contient toutes ces cases, quand le fichier range un tableau colonne par colonne. */
function tableLine(words: PageWord[], cells: string[]): number[] | null {
  const lines: number[][] = [];
  const middle = (i: number) => (words[i]![2] + words[i]![4]) / 2;
  for (const i of words.map((_, i) => i).sort((a, b) => middle(a) - middle(b))) {
    const line = lines[lines.length - 1];
    if (line && middle(i) - middle(line[line.length - 1]!) < (words[i]![4] - words[i]![2]) / 2) line.push(i);
    else lines.push([i]);
  }
  for (const line of lines) {
    line.sort((a, b) => words[a]![1] - words[b]![1]);
    const said = plain(line.map((i) => words[i]![0]).join(""));
    if (cells.every((c) => said.includes(c))) return line;
  }
  return null;
}

/** Un trait par ligne de texte. */
function strokes(words: PageWord[], chosen: number[]): Place[] {
  const boxes: [number, number, number, number][] = [];
  for (const i of chosen) {
    const [, x0, y0, x1, y1] = words[i]!;
    const last = boxes[boxes.length - 1];
    const level = last && Math.abs(y0 + y1 - last[1] - last[3]) < Math.max(y1 - y0, last[3] - last[1]);
    if (last && level && x1 > last[0] && x0 - last[2] < WIDE) {
      boxes[boxes.length - 1] = [Math.min(last[0], x0), Math.min(last[1], y0), Math.max(last[2], x1), Math.max(last[3], y1)];
    } else boxes.push([x0, y0, x1, y1]);
  }
  return boxes.map(([x0, y0, x1, y1]) => ({ left: x0 / 100, top: y0 / 100, width: (x1 - x0) / 100, height: (y1 - y0) / 100 }));
}

/** Les traits de surligneur à poser sur la page ; vide si la phrase n'y est pas retrouvée. */
export function placesOnPage(words: PageWord[], passages: string[][], excerpt = ""): Place[] {
  const owner: number[] = [];
  let text = "";
  words.forEach(([word], i) => {
    const p = plain(word);
    for (let k = 0; k < p.length; k++) owner.push(i);
    text += p;
  });
  const around = plain(excerpt);
  const out: Place[] = [];
  for (const parts of passages) {
    const cells = parts.map(plain).filter(Boolean);
    const needle = cells.join("");
    if (needle.length < 4) continue;
    const runs = cells.length > 1 && !text.includes(needle) ? null : located(text, needle, expected(text, around, needle));
    const chosen = runs ? runs.flatMap(([a, b]) => [...new Set(owner.slice(a, b))]) : cells.length > 1 ? tableLine(words, cells) : null;
    if (chosen) out.push(...strokes(words, chosen));
  }
  return out;
}

/** Bords gauche et droit du texte, en pourcentage : la fenêtre sur la page laisse les marges de côté. */
export function textSpan(words: PageWord[]): [number, number] {
  if (!words.length) return [0, 100];
  return [Math.min(...words.map((w) => w[1])) / 100, Math.max(...words.map((w) => w[3])) / 100];
}

/**
 * Ce qu'un téléphone doit montrer en largeur : les lignes entières, pour lire sans faire glisser la page. Sur une page en
 * colonnes, elles seraient minuscules : la phrase surlignée passe alors avant.
 */
export function readingSpan(words: PageWord[], places: Place[]): [number, number] {
  const text = textSpan(words);
  if (!places.length) return text;
  const from = Math.min(...places.map((m) => m.left));
  const to = Math.max(...places.map((m) => m.left + m.width));
  return text[1] - text[0] <= (to - from) * 1.35 ? text : [from, to];
}

/**
 * Agrandissement de la page dans une fenêtre de `room` pixels de large : ce qu'il faut voir tient en largeur, sauf si ses
 * lettres deviennent illisibles (dépliant, double page) ; elles passent alors avant.
 */
export function fitZoom(view: Pick<PageView, "width" | "height" | "words">, [left, right]: [number, number], room: number): number {
  const whole = Math.min(2.25, Math.max(1, 100 / (right - left + 5)));
  const heights = view.words.map((w) => w[4] - w[2]).sort((a, b) => a - b);
  if (!heights.length) return whole;
  const letters = (heights[heights.length >> 1]! / 10_000) * room * (view.height / view.width) * whole;
  return letters < 5.5 ? Math.min(4, (whole * 8) / letters) : whole;
}
