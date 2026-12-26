// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
/**
 * Le calcul refait par le serveur (ADR-0103), côté écran : ce que chaque chiffre prouve, et « Refaire avec un autre
 * nombre ». La question est reposée avec le nouveau nombre, jamais recalculée ici : une remise ou un délai peut
 * dépendre de ce nombre, et seul le document le dit.
 */

/** Morceau d'une opération. ``o`` : d'où il vient (absent pour un signe) ; ``r`` : numéro de la source. */
export type CalcTerm = { t: string; o?: "document" | "question" | "resultat" | "usuel" | "inconnu"; r?: number };
export type CalcLine = {
  libelle: string;
  termes: CalcTerm[];
  resultat: string;
  unite?: string;
  etat: "juste" | "corrige" | "non_verifie";
  /** Résultat écrit par l'IA, remplacé parce qu'il était faux. */
  avant?: string;
};
export type CalcSummary = { type: "calcul"; lignes: CalcLine[]; verifie: boolean; ecart?: boolean };

const NUMBER = /\d{1,3}(?:[ \u00a0\u202f.]\d{3})+(?!\d)(?:,\d+)?|\d+(?:[.,]\d+)?/g;
const DATE = /\d{1,2}(?:er)?\s+(?:janv|f[ée]vr|mars|avr|mai|juin|juil|ao[uû]t|sept|oct|nov|d[ée]c)\S*(?:\s+\d{4})?|\d{1,2}\/\d{1,2}(?:\/\d{2,4})?/gi;

const value = (text: string) => text.replace(/[ \u00a0\u202f]/g, "").replace(/\.(?=\d{3}(?!\d))/g, "").replace(",", ".");

/** Nombre de la question que l'on peut changer : sa place, son écriture et le mot qui le suit (« personnes »). */
export type AskedNumber = { at: number; text: string; word: string };

/** Nombres de la question réellement entrés dans le calcul (au plus trois). Une date n'est pas un nombre à changer. */
export function askedNumbers(question: string, sheet: CalcSummary): AskedNumber[] {
  const used = new Set(
    sheet.lignes.flatMap((l) => l.termes).filter((x) => x.o === "question" && !new RegExp(DATE.source, "i").test(x.t)).map((x) => value(x.t.match(NUMBER)?.[0] ?? "")),
  );
  const dates = [...question.matchAll(DATE)].map((m) => [m.index, m.index + m[0].length]);
  const out: AskedNumber[] = [];
  for (const m of question.matchAll(NUMBER)) {
    if (!used.has(value(m[0])) || dates.some(([a, b]) => m.index >= a && m.index < b)) continue;
    const after = question.slice(m.index + m[0].length);
    out.push({ at: m.index, text: m[0], word: /^\s*(%|\p{L}[\p{L}'’-]*)/u.exec(after)?.[1] ?? "" });
  }
  return out.slice(0, 3);
}

/** La même question avec d'autres nombres ; ``null`` si rien ne change ou si une saisie n'est pas un nombre. */
export function askAgain(question: string, numbers: AskedNumber[], typed: string[]): string | null {
  let out = "";
  let from = 0;
  let changed = false;
  for (const [i, n] of numbers.entries()) {
    const said = (typed[i] ?? "").trim();
    if (!/^\d[\d \u00a0\u202f]*(?:[.,]\d+)?$/.test(said)) return null;
    changed ||= value(said) !== value(n.text);
    out += question.slice(from, n.at) + said;
    from = n.at + n.text.length;
  }
  return changed ? out + question.slice(from) : null;
}

/** Ce que le calcul affirme d'une source : le surligneur de preuve (ADR-0097) y retrouve la phrase du chiffre. */
export function calcClaims(sheet: CalcSummary | undefined, rank: number): string[] {
  return (sheet?.lignes ?? []).flatMap((l) =>
    l.termes.filter((x) => x.r === rank).map((x) => `${l.libelle.replace(NUMBER, " ").replace(/%/g, " ")} ${x.t}`.replace(/\s+/g, " ").trim()),
  );
}

/** Le calcul en texte, une opération par ligne : il suit la réponse quand on la copie ou la partage. */
export function calcText(sheet: CalcSummary): string {
  return sheet.lignes
    .map((l) => `${l.libelle ? `${l.libelle} : ` : ""}${l.termes.map((x) => x.t).join(" ").replace(/\( /g, "(").replace(/ \)/g, ")")} = ${l.resultat}${l.unite ? ` ${l.unite}` : ""}`)
    .join("\n");
}
