// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Passage tiré d'un tableau, montré comme un tableau : la ligne qui appuie la réponse, et la case du chiffre (ADR-0116).
import type { Ref } from "react";
import { t } from "../i18n";
import type { TableProof } from "../proof";

const a = t.assistant;

export function TableExcerpt({ table, ref }: { table: TableProof; ref?: Ref<HTMLQuoteElement> }) {
  const width = Math.max(table.head.length, ...table.rows.map((r) => r.cells.length));
  const columns = Array.from({ length: width }, (_, i) => i);
  return (
    <blockquote className="excerpt excerpt-table" ref={ref} tabIndex={0}>
      <table>
        {table.caption && <caption>{table.caption}</caption>}
        <thead>
          <tr>
            {columns.map((i) => (
              <th key={i} scope="col">
                {table.head[i] ?? ""}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {table.rows.map((r, n) => (
            <tr key={n} className={r.hit ? "proof" : undefined} title={r.hit ? a.proof : undefined}>
              {columns.map((i) => (
                <td key={i}>{r.marks[i] ? <mark>{r.cells[i]}</mark> : (r.cells[i] ?? "")}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </blockquote>
  );
}
