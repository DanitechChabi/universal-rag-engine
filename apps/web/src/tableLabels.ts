// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Sur téléphone, chaque ligne de tableau devient une fiche (styles.css, « Tableaux sur téléphone ») :
// chaque cellule reçoit le nom de sa colonne (data-label), relu dans l'en-tête du tableau.
export function labelTables(root: ParentNode): void {
  for (const table of root.querySelectorAll<HTMLTableElement>("table.table")) {
    const heads = [...table.querySelectorAll("thead th")].map((th) => th.textContent?.trim() ?? "");
    for (const row of table.querySelectorAll<HTMLTableRowElement>("tbody tr")) {
      let col = 0;
      for (const cell of row.cells) {
        const label = cell.colSpan === 1 ? (heads[col] ?? "") : "";
        if (label && cell.getAttribute("data-label") !== label) cell.setAttribute("data-label", label);
        col += cell.colSpan;
      }
    }
  }
}

/** Tient les étiquettes à jour quand les pages affichent ou rechargent leurs tableaux. */
export function watchTables(root: HTMLElement): () => void {
  let frame = 0;
  const run = () => {
    cancelAnimationFrame(frame);
    frame = requestAnimationFrame(() => labelTables(root));
  };
  const observer = new MutationObserver(run); // listes d'enfants seulement : poser un attribut ne relance rien
  observer.observe(root, { childList: true, subtree: true, characterData: true });
  run();
  return () => {
    observer.disconnect();
    cancelAnimationFrame(frame);
  };
}
