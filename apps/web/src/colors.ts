// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
/**
 * Couleurs d'un code (ADR-0100) : retrouvées telles qu'elles sont écrites (#hex, rgb, hsl), montrées par une
 * pastille, et réunies en palette. Les règles sont celles du serveur (urag_core.atelier) : une couleur changée
 * ici l'est de la même façon dans le fichier téléchargé.
 */

export type Rgb = [number, number, number];
export type FoundColor = { start: number; end: number; raw: string; rgb: Rgb; editable: boolean };
/** Une couleur de la palette : sa valeur, le nom que le code lui donne, et le nombre de fois où elle sert. */
export type PaletteColor = { key: string; rgb: Rgb; name: string | null; count: number };
/** Couleurs changées dans l'aperçu : « r,v,b » d'origine → nouvelle valeur. */
export type Changes = Record<string, Rgb>;

const COLOR =
  /#(?:[0-9a-f]{8}|[0-9a-f]{6}|[0-9a-f]{3,4})\b(?![\w-])|rgba?\(\s*(\d{1,3})[\s,]+(\d{1,3})[\s,]+(\d{1,3})(?:\s*[,/]\s*[\d.]+%?)?\s*\)|hsla?\(\s*([\d.]+)(?:deg)?[\s,]+([\d.]+)%[\s,]+([\d.]+)%(?:\s*[,/]\s*[\d.]+%?)?\s*\)/gi;

export const rgbKey = (c: Rgb) => c.join(",");
export const rgbText = (c: Rgb) => `rgb(${c.join(", ")})`;
export const toHex = (c: Rgb) => `#${c.map((v) => v.toString(16).padStart(2, "0")).join("")}`;
export function fromHex(hex: string): Rgb {
  const h = hex.replace("#", "");
  const d = h.length < 5 ? [...h].map((x) => x + x).join("") : h;
  return [0, 2, 4].map((i) => parseInt(d.slice(i, i + 2), 16)) as Rgb;
}

function fromHsl(h: number, s: number, l: number): Rgb {
  const f = (n: number) => {
    const k = (n + h / 30) % 12;
    return Math.round(255 * (l / 100 - (s / 100) * Math.min(l / 100, 1 - l / 100) * Math.max(-1, Math.min(k - 3, 9 - k, 1))));
  };
  return [f(0), f(8), f(4)];
}

/** Couleurs écrites dans un texte. Un numéro (« #123 » d'un ticket) dans un commentaire n'en est pas une :
 * en dehors d'une feuille de style ou d'une page, seules les formes longues comptent. */
export function colorsIn(text: string, strict = false): FoundColor[] {
  const out: FoundColor[] = [];
  for (const m of text.matchAll(COLOR)) {
    const raw = m[0];
    if (strict && raw.startsWith("#") && raw.length < 7) continue;
    let rgb: Rgb;
    if (m[1] !== undefined) rgb = [Number(m[1]), Number(m[2]), Number(m[3])];
    else if (m[4] !== undefined) rgb = fromHsl(Number(m[4]) % 360, Math.min(100, Number(m[5])), Math.min(100, Number(m[6])));
    else rgb = fromHex(raw);
    if (rgb.some((v) => v > 255)) continue;
    out.push({ start: m.index!, end: m.index! + raw.length, raw, rgb, editable: m[4] === undefined });
  }
  return out;
}

const STYLED = /\.(?:css|html?|svg|scss|less)$/i;
export const isStyled = (name: string) => STYLED.test(name);

/** Palette d'un code : chaque couleur une fois, les plus employées d'abord. Son nom est celui de la variable
 * CSS qui la porte (« --accent »), ou de la constante qui la garde. */
export function palette(files: { nom: string; contenu: string }[]): PaletteColor[] {
  const seen = new Map<string, PaletteColor>();
  for (const file of files) {
    for (const c of colorsIn(file.contenu, !isStyled(file.nom))) {
      if (!c.editable) continue;
      const key = rgbKey(c.rgb);
      const before = file.contenu.slice(Math.max(0, c.start - 60), c.start);
      const name = /(--[\w-]+)\s*:\s*$/.exec(before)?.[1] ?? /\b([A-Za-z_]\w*)\s*[:=]\s*["']?$/.exec(before)?.[1] ?? null;
      const variable = name?.startsWith("--");
      const uses = variable ? file.contenu.split(`var(${name}`).length - 1 : 0;
      const known = seen.get(key);
      if (known) {
        known.count += 1 + uses;
        if (variable && !known.name) known.name = name;
      } else seen.set(key, { key, rgb: c.rgb, name: variable ? name : null, count: 1 + uses });
    }
  }
  return [...seen.values()].sort((x, y) => Number(!!y.name) - Number(!!x.name) || y.count - x.count).slice(0, 30);
}

/** « 138,98,12:20,60,160;… » : la forme attendue par le serveur (paramètre « couleurs »). */
export function encodeChanges(changes: Changes): string {
  return Object.entries(changes)
    .filter(([from, to]) => from !== rgbKey(to))
    .map(([from, to]) => `${from}:${rgbKey(to)}`)
    .join(";");
}

/** Texte du code avec les couleurs choisies, comme dans le fichier téléchargé. */
export function recolor(text: string, changes: Changes): string {
  if (!Object.keys(changes).length) return text;
  let out = "";
  let last = 0;
  for (const c of colorsIn(text)) {
    const to = c.editable ? changes[rgbKey(c.rgb)] : undefined;
    if (!to) continue;
    out += text.slice(last, c.start);
    if (c.raw.startsWith("#")) {
      const d = c.raw.slice(1);
      out += toHex(to) + (d.length === 8 ? d.slice(6) : d.length === 4 ? d[3] + d[3] : "");
    } else out += c.raw.replace(/\(\s*\d{1,3}[\s,]+\d{1,3}[\s,]+\d{1,3}/, `(${to.join(", ")}`).replace(/\s+\)$/, ")");
    last = c.end;
  }
  return out + text.slice(last);
}
