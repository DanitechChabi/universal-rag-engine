// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Coloration du code (ADR-0100). Chargée seulement quand un code s'affiche ; l'analyse rend un arbre, dessiné
// en éléments React par CodeText : rien de la réponse n'est jamais interprété comme du HTML.
import { createLowlight } from "lowlight";
import bash from "highlight.js/lib/languages/bash";
import c from "highlight.js/lib/languages/c";
import cpp from "highlight.js/lib/languages/cpp";
import csharp from "highlight.js/lib/languages/csharp";
import css from "highlight.js/lib/languages/css";
import go from "highlight.js/lib/languages/go";
import ini from "highlight.js/lib/languages/ini";
import java from "highlight.js/lib/languages/java";
import javascript from "highlight.js/lib/languages/javascript";
import json from "highlight.js/lib/languages/json";
import kotlin from "highlight.js/lib/languages/kotlin";
import markdown from "highlight.js/lib/languages/markdown";
import php from "highlight.js/lib/languages/php";
import powershell from "highlight.js/lib/languages/powershell";
import python from "highlight.js/lib/languages/python";
import ruby from "highlight.js/lib/languages/ruby";
import rust from "highlight.js/lib/languages/rust";
import sql from "highlight.js/lib/languages/sql";
import typescript from "highlight.js/lib/languages/typescript";
import vbnet from "highlight.js/lib/languages/vbnet";
import xml from "highlight.js/lib/languages/xml";
import yaml from "highlight.js/lib/languages/yaml";

const low = createLowlight({
  bash, c, cpp, csharp, css, go, ini, java, javascript, json, kotlin, markdown, php, powershell, python, ruby, rust, sql,
  typescript, vbnet, xml, yaml,
});
low.registerAlias({
  bash: ["sh", "shell", "zsh", "console"],
  csharp: ["cs"],
  ini: ["toml", "env", "conf"],
  javascript: ["js", "mjs", "cjs", "jsx"],
  markdown: ["md"],
  powershell: ["ps1", "pwsh"],
  python: ["py"],
  typescript: ["ts", "tsx"],
  vbnet: ["vb", "vba", "bas"],
  xml: ["html", "htm", "svg", "vue"],
  yaml: ["yml"],
});

export type Piece = { text: string; cls: string };
type Node = { type: string; value?: string; children?: Node[]; properties?: { className?: unknown } };

/** Morceaux du code et leur nature (« hljs-keyword »…), dans l'ordre ; ``null`` si le langage n'est pas connu. */
export function pieces(text: string, lang: string): Piece[] | null {
  const name = lang.toLowerCase();
  if (!name || !low.registered(name)) return null;
  const out: Piece[] = [];
  const walk = (node: Node, cls: string) => {
    if (node.type === "text") out.push({ text: node.value ?? "", cls });
    const own = Array.isArray(node.properties?.className) ? (node.properties.className as string[]).join(" ") : cls;
    node.children?.forEach((child) => walk(child, own));
  };
  walk(low.highlight(name, text) as unknown as Node, "");
  return out;
}
