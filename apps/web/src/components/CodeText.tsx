// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Code en couleurs (ADR-0100) : mots du langage colorés, et devant chaque couleur écrite dans le code
// (#hex, rgb, hsl) une pastille de cette couleur. Le texte reste entier : il se sélectionne et se copie tel quel.
import { Fragment, useEffect, useMemo, useState, type ReactNode } from "react";
import { colorsIn, isStyled, rgbText } from "../colors";
import type { Piece } from "../highlight";

type Analyse = (text: string, lang: string) => Piece[] | null;
const LIMIT = 150_000; // au-delà, le texte seul : la coloration ralentirait l'écran
let loaded: Analyse | null = null;

/** Langage d'un fichier d'après son nom, sinon celui annoncé par le bloc. */
export const langOf = (name: string, lang = "") => (/\.([a-z0-9]{1,5})$/i.exec(name)?.[1] ?? lang).toLowerCase();

function useAnalyse(): Analyse | null {
  const [, ready] = useState(!!loaded);
  useEffect(() => {
    if (loaded) return;
    let here = true;
    void import("../highlight").then(
      (m) => {
        loaded = m.pieces;
        if (here) ready(true);
      },
      () => undefined, // hors ligne : le code reste lisible, sans couleurs
    );
    return () => {
      here = false;
    };
  }, []);
  return loaded;
}

type Line = { text: string; cls: string; swatch?: string }[];

/** Découpe les morceaux colorés en lignes, et place les pastilles, sans changer un caractère. */
export function toLines(text: string, parts: Piece[], strict: boolean): Line[] {
  const colors = colorsIn(text, strict);
  const lines: Line[] = [[]];
  let at = 0;
  let next = 0;
  for (const p of parts) {
    let rest = p.text;
    while (rest) {
      while (next < colors.length && colors[next].start < at) next++;
      const mark = colors[next]?.start === at ? rgbText(colors[next].rgb) : undefined;
      const newline = rest.indexOf("\n");
      const stop = (colors[mark ? next + 1 : next]?.start ?? Infinity) - at;
      const piece = rest.slice(0, Math.min(newline < 0 ? rest.length : newline, stop));
      if (piece || mark) lines[lines.length - 1].push({ text: piece, cls: p.cls, swatch: mark });
      at += piece.length;
      rest = rest.slice(piece.length);
      if (rest.startsWith("\n")) {
        lines.push([]);
        at++;
        rest = rest.slice(1);
      }
    }
  }
  return lines;
}

export function CodeText({ text, name = "", lang = "", numbered = false }: { text: string; name?: string; lang?: string; numbered?: boolean }) {
  const analyse = useAnalyse();
  const language = langOf(name, lang);
  const lines = useMemo(() => {
    const parts = (text.length < LIMIT && analyse?.(text, language)) || [{ text, cls: "" }];
    return toLines(text, parts, !isStyled(name || `x.${language}`));
  }, [text, analyse, language, name]);
  const draw = (line: Line): ReactNode =>
    line.map((p, i) => (
      <Fragment key={i}>
        {p.swatch && <span className="swatch" style={{ backgroundColor: p.swatch }} title={p.swatch} aria-hidden />}
        {p.cls ? <span className={p.cls}>{p.text}</span> : p.text}
      </Fragment>
    ));
  if (numbered)
    return lines.map((line, i) => (
      <span key={i} className="pv-line">
        {line.length ? draw(line) : " "}
      </span>
    ));
  return lines.map((line, i) => (
    <Fragment key={i}>
      {i > 0 && "\n"}
      {draw(line)}
    </Fragment>
  ));
}
