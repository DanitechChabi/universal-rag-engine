// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Mise en forme des réponses : sous-ensemble sûr de Markdown (paragraphes, titres, listes, tableaux,
// citations de bloc, gras, italique, code) rendu en éléments React. Aucun HTML n'est interprété, aucun
// lien ni image n'est produit (le serveur les retire déjà) ; les renvois [n] deviennent des citations.
import { Fragment, useEffect, useRef, useState, type ReactNode } from "react";
import { CodeText } from "./components/CodeText";

export type Block =
  | { kind: "p"; text: string }
  | { kind: "h"; level: number; text: string }
  | { kind: "ul" | "ol"; items: string[]; start?: number }
  | { kind: "table"; head: string[]; rows: string[][] }
  | { kind: "quote"; text: string }
  | { kind: "code"; lang: string; text: string }
  | { kind: "hr" };

const BULLET = /^\s*[-*•]\s+(.*)$/;
const NUMBERED = /^\s*(\d{1,3})[.)]\s+(.*)$/;
const HEADING = /^(#{1,4})\s+(.*)$/;
const TABLE_ROW = /^\s*\|.*\|\s*$/;
const TABLE_SEP = /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/;

function cells(line: string): string[] {
  return line.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map((c) => c.trim());
}

/** Découpe le texte en blocs ; tolère un texte en cours de génération (tableau ou liste inachevés). */
export function parseBlocks(text: string): Block[] {
  const lines = text.replace(/\r\n?/g, "\n").split("\n");
  const blocks: Block[] = [];
  let para: string[] = [];
  const flush = () => {
    if (para.length) blocks.push({ kind: "p", text: para.join("\n") });
    para = [];
  };
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    if (!line.trim()) {
      flush();
      continue;
    }
    let m: RegExpMatchArray | null;
    if ((m = line.match(/^\s*```\s*([\w+#.-]*)\s*$/))) {
      // Bloc de code (mode Discussion, ADR-0058) : affiché tel quel, jamais interprété. Toléré inachevé
      // pendant la génération.
      flush();
      const code: string[] = [];
      i++;
      while (i < lines.length && !/^\s*```\s*$/.test(lines[i])) code.push(lines[i++]);
      blocks.push({ kind: "code", lang: m[1] ?? "", text: code.join("\n") });
    } else if (/^\s*(---|\*\*\*|___)\s*$/.test(line)) {
      flush();
      blocks.push({ kind: "hr" });
    } else if ((m = line.match(HEADING))) {
      flush();
      blocks.push({ kind: "h", level: m[1].length, text: m[2] });
    } else if (TABLE_ROW.test(line) && i + 1 < lines.length && TABLE_SEP.test(lines[i + 1])) {
      flush();
      const head = cells(line);
      const rows: string[][] = [];
      i += 2;
      while (i < lines.length && TABLE_ROW.test(lines[i])) rows.push(cells(lines[i++]));
      i--;
      blocks.push({ kind: "table", head, rows });
    } else if (BULLET.test(line) || NUMBERED.test(line)) {
      flush();
      const ordered = !BULLET.test(line);
      const items: string[] = [];
      const start = ordered ? Number(line.match(NUMBERED)![1]) : undefined;
      while (i < lines.length && lines[i].trim()) {
        const b = lines[i].match(ordered ? NUMBERED : BULLET);
        if (b) items.push(ordered ? b[2] : b[1]);
        else if (items.length && /^\s{2,}\S/.test(lines[i])) items[items.length - 1] += ` ${lines[i].trim()}`;
        else break;
        i++;
      }
      i--;
      blocks.push({ kind: ordered ? "ol" : "ul", items, start });
    } else if (/^\s*>\s?/.test(line)) {
      flush();
      const quote: string[] = [];
      while (i < lines.length && /^\s*>\s?/.test(lines[i])) quote.push(lines[i++].replace(/^\s*>\s?/, ""));
      i--;
      blocks.push({ kind: "quote", text: quote.join("\n") });
    } else {
      para.push(line);
    }
  }
  flush();
  return blocks;
}

const INLINE = /(⟦[^⟦⟧\n]*⟧|\*\*[^*\n]+\*\*|__[^_\n]+__|`[^`\n]+`|\*[^*\s][^*\n]*\*|\[\d{1,3}(?:\s*[,;]\s*\d{1,3})*\])/g;

// Reconstitution signalée (ADR-0046) : texte illisible dans le document, complété d'après le contexte.
const RECONSTRUCTED = "Reconstitué : illisible dans le document, complété d'après le contexte";
const ILLEGIBLE = "Illisible dans le document : valeur jamais devinée";

/** Texte en ligne : gras, italique, code et renvois [n] (rendus par `cite`). */
export function inline(text: string, cite: (rank: number, key: string) => ReactNode, keyBase = ""): ReactNode[] {
  const out: ReactNode[] = [];
  let last = 0;
  let k = 0;
  for (const m of text.matchAll(INLINE)) {
    const token = m[0];
    if (m.index! > last) out.push(text.slice(last, m.index));
    const key = `${keyBase}-${k++}`;
    if (token.startsWith("⟦")) {
      const inner = token.slice(1, -1).trim();
      out.push(
        inner === "illisible" || !inner ? (
          <span key={key} className="illegible" title={ILLEGIBLE} aria-label={ILLEGIBLE} tabIndex={0}>
            illisible
          </span>
        ) : (
          <mark key={key} className="reconstructed" title={RECONSTRUCTED} tabIndex={0}>
            <span className="visually-hidden">(reconstitué) </span>
            {inner}
          </mark>
        ),
      );
    } else if (token.startsWith("[")) {
      // « [2] » ou « [1, 3] » (forme normalisée par le serveur à la fin, mais visible pendant la réponse).
      token
        .slice(1, -1)
        .split(/[,;]/)
        .forEach((n, j) => out.push(cite(Number(n.trim()), `${key}-${j}`)));
    }
    else if (token.startsWith("**") || token.startsWith("__"))
      out.push(<strong key={key}>{inline(token.slice(2, -2), cite, key)}</strong>);
    else if (token.startsWith("`")) out.push(<code key={key}>{token.slice(1, -1)}</code>);
    else out.push(<em key={key}>{inline(token.slice(1, -1), cite, key)}</em>);
    last = m.index! + token.length;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}

export function Markdown({ text, cite, after, fold = false }: {
  text: string;
  cite: (rank: number, key: string) => ReactNode;
  after?: ReactNode;
  /** Fichiers repliés sous leur nom (site codé : on regarde le résultat, le code se déplie). */
  fold?: boolean;
}) {
  const blocks = parseBlocks(text);
  const line = (s: string, key: string) =>
    s.split("\n").map((part, i) => (
      <Fragment key={`${key}-l${i}`}>
        {i > 0 && <br />}
        {inline(part, cite, `${key}-l${i}`)}
      </Fragment>
    ));
  return (
    <div className="md">
      {blocks.map((b, i) => {
        const key = `b${i}`;
        const tail = i === blocks.length - 1 ? after : null;
        switch (b.kind) {
          case "p":
            return <p key={key}>{line(b.text, key)}{tail}</p>;
          case "h":
            return b.level <= 2 ? <h3 key={key}>{inline(b.text, cite, key)}{tail}</h3> : <h4 key={key}>{inline(b.text, cite, key)}{tail}</h4>;
          case "quote":
            return <blockquote key={key}>{line(b.text, key)}{tail}</blockquote>;
          case "hr":
            return <hr key={key} />;
          case "code":
            return (
              <Fragment key={key}>
                <CodeBlock lang={b.lang} text={b.text} fold={fold} live={!!tail} />
                {tail}
              </Fragment>
            );
          case "ul":
          case "ol": {
            const Tag = b.kind;
            return (
              <Tag key={key} start={b.kind === "ol" && b.start !== 1 ? b.start : undefined}>
                {b.items.map((item, j) => (
                  <li key={j}>
                    {inline(item, cite, `${key}-${j}`)}
                    {j === b.items.length - 1 ? tail : null}
                  </li>
                ))}
              </Tag>
            );
          }
          case "table":
            return (
              <div key={key} className="md-table">
                <table>
                  <thead>
                    <tr>{b.head.map((h, j) => <th key={j}>{inline(h, cite, `${key}-h${j}`)}</th>)}</tr>
                  </thead>
                  <tbody>
                    {b.rows.map((r, j) => (
                      <tr key={j}>
                        {b.head.map((_, c) => <td key={c}>{inline(r[c] ?? "", cite, `${key}-${j}-${c}`)}</td>)}
                      </tr>
                    ))}
                  </tbody>
                </table>
                {tail}
              </div>
            );
        }
      })}
      {blocks.length === 0 && after}
    </div>
  );
}

const FILE_HINT = /^\s*(?:#|\/\/|--|\/\*|<!--|;|')\s*(?:fichier|file)\s*:\s*([\w./ -]+?)\s*(?:\*\/|-->)?\s*$/i;

/** Bloc de code : son fichier ou son langage, les mots en couleurs, les couleurs montrées (React échappe
 * tout), copie en un geste. Pendant l'écriture, la dernière ligne reste en vue. */
function CodeBlock({ lang, text, fold, live }: { lang: string; text: string; fold: boolean; live: boolean }) {
  const [copied, setCopied] = useState(false);
  const box = useRef<HTMLPreElement>(null);
  useEffect(() => {
    if (live && box.current) box.current.scrollTop = box.current.scrollHeight;
  }, [live, text]);
  const name = FILE_HINT.exec(text.split("\n", 1)[0])?.[1] ?? "";
  const lines = text.split("\n").length;
  const code = (
    <pre ref={box}>
      <code>
        <CodeText text={text} name={name} lang={lang} />
      </code>
    </pre>
  );
  const copy = (
    <button
      type="button"
      className="md-code-copy"
      onClick={(e) => {
        e.preventDefault(); // dans un fichier replié, le bouton ne le déplie pas
        void copyText(text).then((ok) => {
          if (!ok) return;
          setCopied(true);
          window.setTimeout(() => setCopied(false), 1600);
        });
      }}
    >
      {copied ? "Copié" : "Copier"}
    </button>
  );
  if (fold && !live)
    return (
      <details className="md-code">
        <summary>
          <span className={name ? "md-code-file" : ""}>{name || lang || "code"}</span>
          <span className="md-code-lines">{lines} lignes</span>
          {copy}
        </summary>
        {code}
      </details>
    );
  return (
    <figure className="md-code">
      <figcaption>
        <span className={name ? "md-code-file" : ""}>{name || lang || "code"}</span>
        {copy}
      </figcaption>
      {code}
    </figure>
  );
}

/** Texte brut pour la copie et le partage : renvois et marques de mise en forme retirés, texte reconstitué
 * ou illisible signalé en clair (le lecteur de la copie ne voit pas les surlignages). */
export function plainText(text: string): string {
  return text
    .replace(/\s?\[\d{1,3}(?:\s*[,;]\s*\d{1,3})*\]/g, "")
    .replace(/⟦\s*illisible\s*⟧|⟦\s*⟧/g, "[illisible]")
    .replace(/⟦([^⟦⟧\n]*)⟧/g, "[reconstitué : $1]")
    .replace(/^#{1,6}\s+/gm, "")
    .replace(/\*\*([^*]+)\*\*|__([^_]+)__/g, "$1$2")
    .replace(/(^|[\s(])\*([^*\s][^*\n]*)\*/g, "$1$2")
    .replace(/`([^`]+)`/g, "$1");
}

/** Copie dans le presse-papiers, avec un repli pour les contextes où l'API moderne est absente ou refusée
 * (WebView Android, page non sécurisée). ``false`` : la copie n'a pas pu se faire. */
export async function copyText(text: string): Promise<boolean> {
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(text);
      return true;
    }
  } catch {
    // permission refusée : on tente le repli
  }
  try {
    const area = document.createElement("textarea");
    area.value = text;
    area.setAttribute("readonly", "");
    area.style.position = "fixed";
    area.style.opacity = "0";
    document.body.appendChild(area);
    area.select();
    const ok = document.execCommand("copy");
    area.remove();
    return ok;
  } catch {
    return false;
  }
}
